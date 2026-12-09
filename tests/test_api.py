import json

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.engine_adapter import EngineResult
from backend.llm_client import ToolCall
from backend.schemas import Task

BENCHMARK = {"task": "weibull_reliability", "params": {"beta": 2, "eta": 1000, "t": 500, "unit": "h"}}
ANALYZE = "/api/v1/analyze"
CHAT = "/api/v1/agent/chat"


@pytest.fixture
def settings(tmp_path, monkeypatch):
    for name in ("MODE", "ENGINE_FACTORY", "LLM_API_KEY", "LLM_BASE_URL"):
        monkeypatch.delenv(f"RELILAB_{name}", raising=False)
    return Settings(_env_file=None, audit_path=tmp_path / "audit.log")


def test_health_and_swagger(settings):
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/docs").status_code == 200
        assert {ANALYZE, CHAT} <= client.get("/openapi.json").json()["paths"].keys()


def test_swagger_language_switch(settings):
    with TestClient(create_app(settings)) as client:
        english = client.get("/docs").text
        chinese = client.get("/docs?lang=zh").text
        assert '<html lang="en">' in english
        assert 'href="?lang=zh"' in english
        assert '<html lang="zh-CN">' in chinese
        assert 'href="?lang=en"' in chinese
        assert "/openapi-zh.json" in chinese
        labels = client.get("/docs/zh.js")
        assert labels.status_code == 200
        assert '"Execute": "执行"' in labels.text

        translated = client.get("/openapi-zh.json").json()
        original = client.get("/openapi.json").json()
        assert translated["paths"].keys() == original["paths"].keys()
        assert translated["paths"][ANALYZE]["post"]["summary"] == "可靠性计算"
        assert original["paths"][ANALYZE]["post"]["summary"] == "Analyze"
        zh_schemas = translated["components"]["schemas"]
        en_schemas = original["components"]["schemas"]
        assert zh_schemas["AnalyzeRequest"]["properties"].keys() == en_schemas["AnalyzeRequest"]["properties"].keys()
        assert zh_schemas["Status"]["enum"] == en_schemas["Status"]["enum"]


def test_chinese_swagger_behind_url_prefix(settings):
    with TestClient(create_app(settings), root_path="/reliab") as client:
        html = client.get("/docs?lang=zh").text
        assert "/reliab/openapi-zh.json" in html
        assert "/reliab/docs/zh.js" in html
        schema = client.get("/openapi-zh.json").json()
        assert {"url": "/reliab"} in schema["servers"]


def test_production_engine_missing(settings):
    with TestClient(create_app(settings)) as client:
        response = client.post(ANALYZE, json=BENCHMARK).json()
        assert response["status"] == "unavailable"
        assert response["failure_reason"] == "engine_not_configured"
        assert response["result"] is None


def test_production_rejects_mock_factory(settings):
    settings.engine_factory = "backend.engine_adapter:BenchmarkMockEngine"
    with TestClient(create_app(settings)) as client:
        data = client.post(ANALYZE, json=BENCHMARK).json()
    assert data["status"] == "unavailable"
    assert data["failure_reason"] == "simulated_engine_blocked"


def test_validated_benchmark_and_audit(settings):
    settings.mode = "demo"
    with TestClient(create_app(settings)) as client:
        response = client.post(ANALYZE, json={**BENCHMARK, "case_id": "course-benchmark"})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["result"]["simulated"] is True
    assert data["result"]["reliability"] == pytest.approx(.778800783, rel=0, abs=1e-9)
    assert data["result"]["failure_probability"] == pytest.approx(.221199217, rel=0, abs=1e-9)
    assert data["chart_data"]["t"] == [0, 500]
    audit = json.loads(settings.audit_path.read_text(encoding="utf-8"))
    assert audit["case_id"] == "course-benchmark"
    assert audit["trace_id"] == data["trace_id"]
    assert audit["input_parameters"]["params"] == BENCHMARK["params"]
    assert audit["output"]["result"] == data["result"]


class EngineFixture:
    version = "test-member2-adapter"

    def __init__(self, result=None):
        self.result = result

    def compute(self, task, params):
        assert task == Task.WEIBULL
        assert params == BENCHMARK["params"]
        if self.result is None:
            raise RuntimeError("detail should stay private")
        return self.result


@pytest.mark.parametrize(("result", "code"), [
    (None, "engine_error"),
    (EngineResult(1.1, -.1), "result_verification_failed"),
])
def test_failed_engine_output_is_never_published(settings, result, code):
    with TestClient(create_app(settings, engine=EngineFixture(result))) as client:
        data = client.post(ANALYZE, json=BENCHMARK).json()
    assert data["status"] == "unavailable"
    assert data["failure_reason"] == code
    assert data["result"] is None
    assert data["chart_data"] == {}


def test_json_and_parameter_errors(settings):
    with TestClient(create_app(settings)) as client:
        malformed = client.post(ANALYZE, content="{", headers={"Content-Type": "application/json"})
        assert malformed.status_code == 422
        assert malformed.json()["failure_reason"] == "invalid_json"
        nonfinite = '{"task":"weibull_reliability","params":{"beta":2,"eta":1000,"t":1e400,"unit":"h"}}'
        assert client.post(ANALYZE, content=nonfinite, headers={"Content-Type": "application/json"}).json()["status"] == "invalid"
        assert client.post(ANALYZE, json={"task": "unknown"}).json()["failure_reason"] == "unsupported_task"
        assert client.post(ANALYZE, json={"task": BENCHMARK["task"]}).json()["status"] == "needs_info"


def test_chat_api_full_flow_and_followup(settings):
    class TestModel:
        def select(self, messages, tools):
            if tools[0]["function"]["name"] == "select_explanation":
                return [ToolCall("select_explanation", '{"focus":"model","language":"en"}')]
            args = {"beta": 2, "t": 500, "unit": "h"}
            if "eta=1000" in messages[-1]["content"]:
                args["eta"] = 1000
            return [ToolCall("weibull_reliability", json.dumps(args))]

    fixture = EngineFixture(EngineResult(.778800783, .221199217, ((0, 1), (500, .778800783))))
    with TestClient(create_app(settings, engine=fixture, llm=TestModel())) as client:
        first = "Calculate Weibull reliability at 500 hours with beta=2."
        missing = client.post(CHAT, json={"message": first, "case_id": "chat-1"}).json()
        assert missing["status"] == "needs_info"
        assert "eta" in missing["question"]
        answer = client.post(CHAT, json={"message": "eta=1000 hours", "history": [first], "case_id": "chat-1"}).json()
    assert answer["status"] == "ok"
    assert "0.778800783" in answer["explanation"]
    assert answer["trace_id"] != missing["trace_id"]
    event = json.loads(settings.audit_path.read_text(encoding="utf-8").splitlines()[-1])
    assert event["model"] == settings.llm_model
    assert event["engine_version"] == fixture.version
    assert event["case_id"] == "chat-1"


def test_audit_redacts_key(settings):
    from pydantic import SecretStr

    settings.llm_api_key = SecretStr("local-test-sensitive-value")
    with TestClient(create_app(settings)) as client:
        data = client.post(ANALYZE, json={
            **BENCHMARK, "case_id": "local-test-sensitive-value",
            "params": {**BENCHMARK["params"], "api_key": "another-sensitive-value"},
        }).json()
    assert data["status"] == "invalid"
    log = settings.audit_path.read_text(encoding="utf-8")
    assert "local-test-sensitive-value" not in log
    assert "another-sensitive-value" not in log
