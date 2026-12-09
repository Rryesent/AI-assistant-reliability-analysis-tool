import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .schemas import Check, Status, Task

TIME_TOL = 1e-9
PROB_TOL = 1e-8
UNIT_SECONDS = {"s": 1, "min": 60, "h": 3600, "d": 86400}
UNIT_ALIASES = {
    **{unit: unit for unit in UNIT_SECONDS},
    "sec": "s", "second": "s", "seconds": "s", "秒": "s",
    "minute": "min", "minutes": "min", "分钟": "min",
    "hr": "h", "hour": "h", "hours": "h", "小时": "h",
    "day": "d", "days": "d", "天": "d",
}
TASK_FIELDS = {
    Task.EXPONENTIAL: {"failure_rate", "rate_unit", "constant_failure_rate"},
    Task.WEIBULL: {"beta", "eta", "eta_unit"},
    Task.SERIES: {"components", "independent", "same_mission_time"},
    Task.PARALLEL: {"components", "independent", "same_mission_time"},
}


def checked_number(raw: object) -> float | None:
    if type(raw) not in (int, float):
        return None
    try:
        value = float(raw)
    except OverflowError:
        return None
    return value if math.isfinite(value) else None


def unit_code(raw: object) -> str | None:
    return UNIT_ALIASES.get(raw.strip().lower()) if isinstance(raw, str) else None


@dataclass
class Gate:
    params: dict[str, Any] = field(default_factory=dict)
    checks: list[Check] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)

    @property
    def status(self) -> Status:
        if any(check.status == "fail" for check in self.checks):
            return Status.INVALID
        if any(check.status == "pending" for check in self.checks):
            return Status.NEEDS_INFO
        return Status.OK

    def add(self, code: str, status: str, message: str, *fields: str) -> None:
        self.checks.append(Check(code=code, status=status, message=message, fields=list(fields)))


def _number(gate: Gate, raw: object, name: str, *, positive=False, probability=False):
    if raw is None:
        gate.add("missing_parameter", "pending", f"Provide {name}.", name)
        return None
    value = checked_number(raw)
    if value is None or value < 0 or (positive and value == 0) or (probability and value > 1):
        condition = "between 0 and 1" if probability else "greater than 0" if positive else "nonnegative"
        gate.add("invalid_number", "fail", f"{name} must be a finite number {condition}.", name)
        return None
    return value


def _unit(gate: Gate, raw: object, name: str) -> str | None:
    if raw is None:
        gate.add("missing_unit", "pending", f"Provide {name} (s, min, h or d).", name)
        return None
    normalized = unit_code(raw)
    if normalized is None:
        gate.add("invalid_unit", "fail", f"{name} must be s, min, h or d.", name)
    return normalized


def _confirm(gate: Gate, raw: object, field: str, label: str) -> None:
    if raw is True:
        gate.add(field, "pass", f"{label} confirmed.", field)
        gate.assumptions.append(label)
    elif raw is None:
        gate.add(field, "pending", f"Confirm {label.lower()}.", field)
    else:
        gate.add(field, "fail", f"{label} requires the JSON boolean true.", field)


def _convert(gate: Gate, value: float | None, scale: float, name: str) -> float | None:
    if value is None:
        return None
    converted = value * scale
    if not math.isfinite(converted) or (value != 0 and converted == 0):
        gate.add("unit_conversion_range", "fail", f"{name} is outside the numeric range after unit conversion.", name)
        return None
    return converted


def _components(gate: Gate, params: Mapping[str, Any], mission: float | None, unit: str | None) -> None:
    _confirm(gate, params.get("independent"), "independent", "Independent component failures")
    raw = params.get("components")
    if raw is None or raw == []:
        gate.add("missing_components", "pending", "Provide the component reliabilities.", "components")
        return
    if not isinstance(raw, list) or len(raw) > 1000:
        gate.add("invalid_components", "fail", "components must be an array of 1 to 1000 values.", "components")
        return
    if any(not isinstance(component, Mapping) for component in raw) or params.get("same_mission_time") is not None:
        _confirm(gate, params.get("same_mission_time"), "same_mission_time", "Same mission time for all components")
    values = []
    for index, component in enumerate(raw):
        name = f"components[{index}]"
        if isinstance(component, Mapping):
            if component.keys() - {"reliability", "t", "unit"}:
                gate.add("unknown_component_field", "fail", f"{name} accepts reliability, t and unit.", name)
            component_t = _number(gate, component.get("t"), f"{name}.t")
            component_unit = _unit(gate, component.get("unit"), f"{name}.unit")
            reliability = _number(gate, component.get("reliability"), f"{name}.reliability", probability=True)
            if component_t is not None and component_unit and mission is not None and unit:
                scale = UNIT_SECONDS[component_unit] / UNIT_SECONDS[unit]
                normalized_t = _convert(gate, component_t, scale, f"{name}.t")
                if normalized_t is not None and not math.isclose(normalized_t, mission, rel_tol=TIME_TOL, abs_tol=0):
                    gate.add("mission_time_mismatch", "fail", f"{name} has a different mission time.", f"{name}.t", "t")
        else:
            reliability = _number(gate, component, name, probability=True)
        if reliability is not None:
            values.append(reliability)
    gate.params["components"] = values
    if gate.status == Status.OK and params.get("same_mission_time") is None:
        gate.add("same_mission_time", "pass", "Component times match the mission time.")
        gate.assumptions.append("Component times match the mission time")


def validate_input(task: Task, params: Mapping[str, Any]) -> Gate:
    gate = Gate()
    if params.keys() - TASK_FIELDS[task] - {"t", "unit"}:
        gate.add("unknown_parameter", "fail", "The request contains fields outside the task parameter schema.")
    t = _number(gate, params.get("t"), "t")
    unit = _unit(gate, params.get("unit"), "unit")
    gate.params.update(t=t, unit=unit)
    if task.is_system:
        _components(gate, params, t, unit)
    elif task == Task.WEIBULL:
        beta = _number(gate, params.get("beta"), "beta", positive=True)
        eta = _number(gate, params.get("eta"), "eta", positive=True)
        eta_unit = _unit(gate, params.get("eta_unit", unit), "eta_unit") if "eta_unit" in params else unit
        if eta_unit and unit:
            eta = _convert(gate, eta, UNIT_SECONDS[eta_unit] / UNIT_SECONDS[unit], "eta")
        gate.params.update(beta=beta, eta=eta)
        gate.assumptions.append("Two-parameter Weibull distribution with location zero")
    else:
        rate = _number(gate, params.get("failure_rate"), "failure_rate")
        rate_unit = _unit(gate, params.get("rate_unit"), "rate_unit") if "rate_unit" in params else unit
        if rate_unit and unit:
            rate = _convert(gate, rate, UNIT_SECONDS[unit] / UNIT_SECONDS[rate_unit], "failure_rate")
        gate.params["failure_rate"] = rate
        if "constant_failure_rate" in params:
            _confirm(gate, params["constant_failure_rate"], "constant_failure_rate", "Constant failure rate")
        else:
            gate.assumptions.append("Constant failure rate assumed by the exponential model")
    if gate.status == Status.OK:
        gate.add("input_validated", "pass", "Required parameters, units and model assumptions validated.")
    return gate


def verify_result(task: Task, params: Mapping[str, Any], reliability: object, failure_probability: object,
                  curve: tuple[tuple[float, float], ...]) -> Check:
    r, f = checked_number(reliability), checked_number(failure_probability)
    if r is None or f is None or not (0 <= r <= 1 and 0 <= f <= 1):
        return Check(code="probability_range", status="fail", message="Engine probabilities must be finite in [0, 1].")
    if not math.isclose(r + f, 1, rel_tol=0, abs_tol=PROB_TOL):
        return Check(code="probability_complement", status="fail", message="R and F must sum to 1.")
    if task.is_system:
        values = params["components"]
        if task == Task.SERIES and r > min(values) + PROB_TOL:
            return Check(code="series_bound", status="fail", message="Series reliability exceeds a component reliability.")
        if task == Task.PARALLEL and r < max(values) - PROB_TOL:
            return Check(code="parallel_bound", status="fail", message="Parallel reliability is below a component reliability.")
    if (not task.is_system and params["t"] == 0) or (task == Task.EXPONENTIAL and params["failure_rate"] == 0):
        if not math.isclose(r, 1, rel_tol=0, abs_tol=PROB_TOL):
            return Check(code="initial_reliability", status="fail", message="This model requires reliability of 1.")
    if not task.is_system or curve:
        problem = _curve_problem(task, params, r, curve)
        if problem:
            return Check(code="invalid_curve", status="fail", message=problem)
    return Check(code="result_verified", status="pass", message="Probabilities and applicable curve checks passed.")


def _curve_problem(task: Task, params: Mapping[str, Any], result: float, curve) -> str | None:
    if not curve:
        return "A time-dependent model requires a reliability curve."
    previous_t = -1.0
    previous_r = 1.0
    mission_seen = False
    for time, probability in curve:
        t, r = checked_number(time), checked_number(probability)
        if t is None or r is None or t < 0 or not 0 <= r <= 1:
            return "Curve times must be finite and nonnegative and probabilities must be in [0, 1]."
        if t <= previous_t or r > previous_r + PROB_TOL:
            return "Curve times must strictly increase and reliability must be nonincreasing."
        if task == Task.EXPONENTIAL and params["failure_rate"] == 0 and not math.isclose(r, 1, rel_tol=0, abs_tol=PROB_TOL):
            return "Zero failure rate requires a constant reliability curve of 1."
        if math.isclose(t, params["t"], rel_tol=TIME_TOL, abs_tol=0):
            if not math.isclose(r, result, rel_tol=0, abs_tol=PROB_TOL):
                return "Curve value at the mission time disagrees with the reported reliability."
            mission_seen = True
        previous_t, previous_r = t, r
    if not task.is_system and (curve[0][0] != 0 or not math.isclose(curve[0][1], 1, rel_tol=0, abs_tol=PROB_TOL)):
        return "Curve must start at R(0) = 1."
    if not mission_seen:
        return "Curve must include the mission time."
    return None
