"""Connect the backend's validated requests to the bundled member 2 engine."""

import math
from collections.abc import Callable
from functools import partial
from typing import Any

from engine import ENGINE_VERSION, analyze
from engine.distributions import (
    exponential_failure_probability,
    exponential_reliability,
    weibull_failure_probability,
    weibull_reliability,
)
from engine.units import convert_duration, convert_failure_rate

from .engine_adapter import EngineResult, EngineUnavailable, ReliabilityEngine
from .schemas import Task

CURVE_INTERVALS = 100


def _finite_conversion(value: float, converted: float) -> float:
    if not math.isfinite(converted) or (value != 0 and converted == 0):
        raise EngineUnavailable("The input cannot be represented in the engine's hour-based units.")
    return converted


def _to_hours(t: float, unit: str) -> float:
    return _finite_conversion(t, convert_duration(t, unit, "h"))


def _engine_result(request: dict[str, Any]) -> dict[str, Any]:
    response = analyze(request)
    if response["status"] != "ok":
        raise EngineUnavailable("Member 2 engine rejected the calculation.")
    return response["result"]


def _system_result(task: Task, params: dict[str, Any]) -> EngineResult:
    structure = "series" if task == Task.SERIES else "parallel"
    system = _engine_result({"structure": structure, "R": params["components"]})
    result = _engine_result({"task": "basic_reliability", "R": system["R_system"]})
    return EngineResult(reliability=result["R"], failure_probability=result["F"])


def _distribution_result(
    t: float, unit: str, reliability: Callable[[float], float], failure: Callable[[float], float],
) -> EngineResult:
    mission_h = _to_hours(t, unit)
    mission_r = reliability(mission_h)
    if t == 0:
        return EngineResult(mission_r, failure(mission_h), ((0.0, mission_r),))
    times = dict.fromkeys(t * (index / CURVE_INTERVALS) for index in range(CURVE_INTERVALS))
    # Convert each point to hours for calculation; retain the requested unit for the chart.
    curve = tuple((point, reliability(convert_duration(point, unit, "h"))) for point in times if point < t)
    return EngineResult(mission_r, failure(mission_h), (*curve, (t, mission_r)))


class Member2Engine:
    version = ENGINE_VERSION

    def compute(self, task: Task, params: dict[str, Any]) -> EngineResult:
        if task.is_system:
            return _system_result(task, params)

        unit = "day" if params["unit"] == "d" else params["unit"]
        if task == Task.WEIBULL:
            theta_h = _to_hours(params["eta"], unit)
            reliability = partial(weibull_reliability, params["beta"], theta_h)
            failure = partial(weibull_failure_probability, params["beta"], theta_h)
        elif task == Task.EXPONENTIAL:
            rate = params["failure_rate"]
            lambda_per_h = _finite_conversion(rate, convert_failure_rate(rate, unit, "h"))
            reliability = partial(exponential_reliability, lambda_per_h)
            failure = partial(exponential_failure_probability, lambda_per_h)
        else:
            raise EngineUnavailable("Unsupported distribution task.")
        return _distribution_result(params["t"], unit, reliability, failure)


def create_engine() -> ReliabilityEngine:
    return Member2Engine()
