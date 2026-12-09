import math

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.llm_client import ToolCall


@pytest.fixture
def settings(tmp_path):
    return Settings(
        _env_file=None,
        mode="production",
        llm_api_key=None,
        engine_factory="backend.member2_adapter:create_engine",
        audit_path=tmp_path / "audit.log",
    )


@pytest.mark.parametrize(("task", "params", "reliability"), [
    (
        "weibull_reliability",
        {"t": 500, "unit": "h", "beta": 2, "eta": 1000},
        0.7788007830714049,
    ),
    (
        "weibull_reliability",
        {"t": 2, "unit": "d", "beta": 2, "eta": 24, "eta_unit": "h"},
        math.exp(-4),
    ),
    (
        "weibull_reliability",
        {"t": 0, "unit": "h", "beta": 0.6, "eta": 1000},
        1.0,
    ),
    (
        "exponential_reliability",
        {"t": 2, "unit": "h", "failure_rate": 0.002, "rate_unit": "min"},
        math.exp(-0.24),
    ),
    (
        "exponential_reliability",
        {"t": 30, "unit": "s", "failure_rate": 0},
        1.0,
    ),
    (
        "series_system_reliability",
        {"t": 1, "unit": "h", "components": [0.9, 0.8], "independent": True, "same_mission_time": True},
        0.72,
    ),
    (
        "parallel_system_reliability",
        {"t": 1, "unit": "h", "components": [0.9, 0.8], "independent": True, "same_mission_time": True},
        0.98,
    ),
])
def test_real_engine_via_http(settings, task, params, reliability):
    with TestClient(create_app(settings)) as client:
        response = client.post("/api/v1/analyze", json={"task": task, "params": params})

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok", data
    assert data["result"]["engine_version"] == "0.1.1"
    assert data["result"]["simulated"] is False
    assert data["result"]["reliability"] == pytest.approx(reliability)
    assert data["result"]["failure_probability"] == pytest.approx(1 - reliability)
    if "system" in task:
        assert data["chart_data"] == {}
    else:
        chart = data["chart_data"]
        assert chart["unit"] == params["unit"]
        assert chart["t"][0] == 0
        assert chart["t"][-1] == params["t"]
        assert chart["reliability"][-1] == pytest.approx(reliability)


def test_agent_uses_member2_engine(settings):
    class ModelFixture:
        def select(self, messages, tools):
            if tools[0]["function"]["name"] == "select_explanation":
                return [ToolCall("select_explanation", '{"focus":"summary","language":"en"}')]
            return [ToolCall("weibull_reliability", '{"beta":2,"eta":1000,"t":1000,"unit":"h"}')]

    with TestClient(create_app(settings, llm=ModelFixture())) as client:
        data = client.post("/api/v1/agent/chat", json={
            "message": "Calculate Weibull reliability after 1000 hours with beta=2 and eta=1000 hours.",
        }).json()
    assert data["status"] == "ok", data
    assert data["result"]["simulated"] is False
    assert data["result"]["reliability"] == pytest.approx(math.exp(-1))
    assert "0.3678794412" in data["explanation"]


@pytest.mark.parametrize("schema_path", ["/openapi.json", "/openapi-zh.json"])
def test_swagger_examples_return_verified_results(settings, schema_path):
    class ModelFixture:
        def select(self, messages, tools):
            if tools[0]["function"]["name"] == "select_explanation":
                return [ToolCall("select_explanation", '{"focus":"summary","language":"zh"}')]
            return [ToolCall("weibull_reliability", '{"beta":2,"eta":1000,"t":500,"unit":"h"}')]

    with TestClient(create_app(settings, llm=ModelFixture())) as client:
        paths = client.get(schema_path).json()["paths"]
        for path in ("/api/v1/analyze", "/api/v1/agent/chat"):
            content = paths[path]["post"]["requestBody"]["content"]["application/json"]
            data = client.post(path, json=content["examples"]["weibull"]["value"]).json()
            assert data["status"] == "ok", data
            assert data["result"]["simulated"] is False
            assert data["result"]["reliability"] == pytest.approx(math.exp(-0.25))
            if path.endswith("/chat"):
                assert "0.7788007831" in data["explanation"]
                assert data["question"] is None
