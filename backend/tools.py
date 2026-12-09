import json
from typing import Any

from .engine_adapter import BenchmarkMockEngine, EngineResult, EngineUnavailable, ReliabilityEngine
from .schemas import AnalysisResponse, ChartData, Check, PublishedResult, Status, Task
from .validator import validate_input, verify_result


TIME = {
    "t": {"type": "number", "description": "Explicitly supplied mission time."},
    "unit": {"type": "string", "description": "The mission time unit, such as h, min, s or d."},
}
SYSTEM = {
    "components": {
        "type": "array",
        "items": {"anyOf": [
            {"type": "number"},
            {"type": "object", "additionalProperties": False, "properties": {
                "reliability": {"type": "number"}, "t": TIME["t"], "unit": TIME["unit"],
            }},
        ]},
    },
    "independent": {"type": "boolean", "description": "Only when the user addresses failure independence."},
    "same_mission_time": {"type": "boolean", "description": "Explicit shared mission time for component values."},
    "independence_quote": {"type": "string", "description": "Verbatim user statement confirming independence."},
    "mission_time_quote": {"type": "string", "description": "Verbatim user statement confirming shared mission time."},
}
PARAMETERS = {
    Task.EXPONENTIAL: {
        "failure_rate": {"type": "number"}, "rate_unit": {"type": "string", "description": "Denominator time unit."},
        "constant_failure_rate": {"type": "boolean"},
    },
    Task.WEIBULL: {
        "beta": {"type": "number"}, "eta": {"type": "number"}, "eta_unit": {"type": "string"},
    },
    Task.SERIES: SYSTEM,
    Task.PARALLEL: SYSTEM,
}


def function_tool(name: str, description: str, properties: dict, required: tuple = ()) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name, "description": description,
            "parameters": {"type": "object", "properties": properties, "required": list(required),
                           "additionalProperties": False},
        },
    }


ANALYSIS_TOOLS = [
    function_tool(task.value, f"Extract supplied parameters for {task.value}. Omit unknown parameters.",
                  {**TIME, **properties})
    for task, properties in PARAMETERS.items()
]
TASK_BY_TOOL = {task.value: task for task in PARAMETERS}
TRIAGE_TOOL = function_tool(
    "clarify_task", "Use if the analysis task is unclear or unsupported.",
    {"reason": {"type": "string", "enum": ["unknown_task", "unsupported_task"]}}, ("reason",),
)


class ToolInputError(ValueError):
    pass


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    values = {}
    for key, value in pairs:
        if key in values:
            raise ToolInputError("duplicate key")
        values[key] = value
    return values


def parse_tool_arguments(raw: str) -> dict[str, Any]:
    if not isinstance(raw, str) or len(raw) > 32000:
        raise ToolInputError("invalid tool argument size")
    try:
        value = json.loads(raw, object_pairs_hook=_unique_keys)
    except (ValueError, RecursionError) as exc:
        raise ToolInputError("malformed tool JSON") from exc
    if not isinstance(value, dict):
        raise ToolInputError("tool arguments must be an object")
    return value


def calculate(response: AnalysisResponse, task_name: str, params: dict[str, Any],
              engine: ReliabilityEngine | None, engine_reason: str | None,
              dataset_id: str | None = None) -> AnalysisResponse:
    try:
        response.task = Task(task_name)
    except ValueError:
        response.status = Status.INVALID
        response.failure_reason = "unsupported_task"
        response.checks.append(Check(code="unsupported_task", status="fail",
                                     message="Choose a supported reliability analysis task."))
        return response
    task = response.task
    gate = validate_input(task, params)
    response.assumptions = gate.assumptions
    response.checks = gate.checks
    response.status = gate.status
    if gate.status != Status.OK:
        response.failure_reason = "missing_information" if gate.status == Status.NEEDS_INFO else "invalid_parameters"
        questions = [check.message for check in gate.checks if check.status == "pending"]
        response.question = " ".join(questions) or None
        return response
    if dataset_id is not None:
        return _unavailable(response, "dataset_lookup_unavailable", "Dataset lookup is unavailable. Submit parameters directly.")
    if engine is None:
        return _unavailable(response, engine_reason or "engine_not_configured", "The reliability engine is unavailable.")

    # Preserve the gate's canonical parameters for verification even if the adapter mutates its input.
    adapter_params = dict(gate.params)
    if task.is_system:
        adapter_params["components"] = list(gate.params["components"])
    try:
        output = engine.compute(task, adapter_params)
        if not isinstance(output, EngineResult) or not isinstance(output.curve, tuple):
            raise TypeError("Expected an EngineResult.")
        verification = verify_result(task, gate.params, output.reliability, output.failure_probability, output.curve)
    except EngineUnavailable:
        if isinstance(engine, BenchmarkMockEngine):
            return _unavailable(response, "demo_fixture_only", "The demo fixture covers only the Weibull benchmark.")
        return _unavailable(response, "engine_task_unavailable", "The configured engine cannot perform this calculation.")
    except Exception:
        return _unavailable(response, "engine_error", "The engine failed to return a valid result.")
    response.checks.append(verification)
    if verification.status != "pass":
        response.status = Status.UNAVAILABLE
        response.failure_reason = "result_verification_failed"
        return response
    simulated = getattr(engine, "simulated", False) is True
    response.result = PublishedResult(
        reliability=output.reliability, failure_probability=output.failure_probability,
        t=gate.params["t"], unit=gate.params["unit"], engine_version=engine.version,
        simulated=simulated,
    )
    if output.curve:
        response.chart_data = ChartData(unit=gate.params["unit"], t=[point[0] for point in output.curve],
                                       reliability=[point[1] for point in output.curve])
    if simulated:
        response.warnings.append("Simulated result from the recorded demo benchmark.")
    return response


def _unavailable(response: AnalysisResponse, code: str, message: str) -> AnalysisResponse:
    response.status = Status.UNAVAILABLE
    response.failure_reason = code
    response.warnings.append(message)
    return response
