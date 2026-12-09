import json

import httpx
import pytest
from openai import OpenAI

from backend.agent import run_chat
from backend.config import Settings
from backend.engine_adapter import BenchmarkMockEngine
from backend.llm_client import OpenAIChat, ToolCall
from backend.schemas import AnalysisResponse, ChatRequest, Status

QUESTION = "Calculate the reliability after 500 hours, assuming Weibull with beta=2 and eta=1000 hours."


class ScriptedModel:
    def __init__(self, *steps):
        self.steps = iter(steps)

    def select(self, messages, tools):
        return next(self.steps)


def chat(model, engine=None):
    return run_chat(ChatRequest(message=QUESTION), AnalysisResponse(status=Status.UNAVAILABLE),
                    model, engine, None, {})


@pytest.mark.parametrize("call", [
    ToolCall("unknown_tool", "{}"),
    ToolCall("weibull_reliability", "{"),
    ToolCall("weibull_reliability", "[]"),
    ToolCall("weibull_reliability", '{"beta":2,"beta":3}'),
    ToolCall("weibull_reliability", '{"unit":"h","beta":2,"eta":1000,"t":500,"bypass":true}'),
])
def test_rejects_illegal_tool_arguments(call):
    assert chat(ScriptedModel([call])).status == Status.INVALID


def test_chat_requests_missing_eta_without_engine():
    model = ScriptedModel([ToolCall("weibull_reliability", '{"beta":2,"t":500,"unit":"h"}')])
    result = chat(model)
    assert result.status == Status.NEEDS_INFO
    assert result.result is None
    assert "eta" in result.question


def test_chat_does_not_accept_an_unsupplied_eta():
    call = ToolCall("weibull_reliability", '{"beta":2,"eta":1000,"t":500,"unit":"h"}')
    request = ChatRequest(message="Calculate Weibull reliability at 500 hours with beta=2.")
    response = run_chat(request, AnalysisResponse(status=Status.UNAVAILABLE),
                        ScriptedModel([call]), BenchmarkMockEngine(), None, {})
    assert response.status == Status.NEEDS_INFO
    assert response.result is None
    assert "eta" in response.question


def test_chat_requires_source_for_independence():
    params = {"components": [.8, .9], "t": 5, "unit": "h", "independent": True, "same_mission_time": True,
              "independence_quote": "assume independence", "mission_time_quote": "both at 5 hours"}
    request = ChatRequest(message="Series system with 0.8 and 0.9 reliability, both at 5 hours.")
    call = ToolCall("series_system_reliability", json.dumps(params))
    response = run_chat(request, AnalysisResponse(status=Status.UNAVAILABLE),
                        ScriptedModel([call]), None, None, {})
    assert response.status == Status.NEEDS_INFO
    assert "independent" in response.question.lower()


def test_missing_key():
    client = OpenAIChat(Settings(_env_file=None, llm_api_key=None))
    assert chat(client).failure_reason == "missing_api_key"


def make_sdk(handler, retries=0):
    client = OpenAI(
        api_key="fake-test-key", base_url="https://api.deepseek.com", max_retries=retries, timeout=1,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    config = Settings(_env_file=None, llm_base_url="https://api.deepseek.com")
    return OpenAIChat(config, client)


def test_sdk_timeout():
    attempts = 0

    def handler(request):
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("test", request=request)

    model = make_sdk(handler, retries=1)
    try:
        response = chat(model)
        assert response.status == Status.UNAVAILABLE
        assert response.failure_reason == "model_timeout"
        assert attempts == 2
    finally:
        model.close()


def test_native_function_call_and_explanation():
    def handler(request):
        payload = json.loads(request.content)
        assert payload["thinking"] == {"type": "disabled"}
        names = [tool["function"]["name"] for tool in payload["tools"]]
        if "weibull_reliability" in names:
            name = "weibull_reliability"
            arguments = {"beta": 2, "eta": 1000, "t": 500, "unit": "h"}
        else:
            assert names == ["select_explanation"]
            assert "0.778800783" in payload["messages"][0]["content"]
            name = "select_explanation"
            arguments = {"focus": "checks", "language": "en"}
        return httpx.Response(200, json={
            "id": "test", "object": "chat.completion", "created": 1, "model": "test-model",
            "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
                "role": "assistant", "content": None, "tool_calls": [{
                    "id": "call_1", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)},
                }],
            }}],
        })

    model = make_sdk(handler)
    try:
        response = chat(model, BenchmarkMockEngine())
        assert response.status == Status.OK
        assert response.result.reliability == pytest.approx(.778800783, abs=1e-9, rel=0)
        assert response.result.failure_probability == pytest.approx(.221199217, abs=1e-9, rel=0)
        assert response.result.simulated
        assert "0.778800783" in response.explanation
    finally:
        model.close()
