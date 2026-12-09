"""Explicit time-unit conversion helpers."""

from __future__ import annotations

from typing import Any

from .response import EngineError
from .validation import as_number


# Duration in hours represented by one unit.
_HOURS_PER_UNIT = {
    "s": 1.0 / 3600.0,
    "second": 1.0 / 3600.0,
    "seconds": 1.0 / 3600.0,
    "min": 1.0 / 60.0,
    "minute": 1.0 / 60.0,
    "minutes": 1.0 / 60.0,
    "h": 1.0,
    "hr": 1.0,
    "hour": 1.0,
    "hours": 1.0,
    "day": 24.0,
    "days": 24.0,
    "week": 168.0,
    "weeks": 168.0,
    "year": 8760.0,
    "years": 8760.0,
}


def _normalized(unit: str) -> str:
    normalized = unit.strip().lower()
    if normalized not in _HOURS_PER_UNIT:
        raise EngineError(
            "invalid",
            "unsupported_time_unit",
            field_name="unit",
            invalid_value=unit,
            formula_ids=["F024"],
        )
    return normalized


def convert_duration(value: Any, from_unit: str, to_unit: str) -> float:
    """Convert a duration between explicitly named units."""

    number = as_number(value, "time", formula_ids=["F024"])
    source = _normalized(from_unit)
    target = _normalized(to_unit)
    return number * _HOURS_PER_UNIT[source] / _HOURS_PER_UNIT[target]


def convert_failure_rate(value: Any, from_unit: str, to_unit: str) -> float:
    """Convert a failure rate expressed per time unit."""

    number = as_number(value, "failure_rate", formula_ids=["F024"])
    source_name = from_unit.strip().lower()
    target_name = to_unit.strip().lower()
    if source_name.startswith("per_"):
        source_name = source_name[4:]
    if target_name.startswith("per_"):
        target_name = target_name[4:]
    source = _normalized(source_name)
    target = _normalized(target_name)
    return number * _HOURS_PER_UNIT[target] / _HOURS_PER_UNIT[source]


def convert_time_unit(
    params: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> dict[str, Any]:
    from .response import success

    value = params.get("value")
    if value is None and "t_value" in params:
        value = params["t_value"]
    from_unit = params.get("from_unit")
    to_unit = params.get("to_unit")
    if value is None or from_unit is None or to_unit is None:
        raise EngineError(
            "needs_info",
            "required_fields_missing",
            required=["value", "from_unit", "to_unit"],
            formula_ids=["F024"],
        )
    converted = convert_duration(value, str(from_unit), str(to_unit))
    return success(
        {"value": converted, "from_unit": from_unit, "to_unit": to_unit},
        assumptions=["calendar year uses 8760 hours"],
        checks={"result_finite": converted == converted},
        formula_ids=["F024"],
        trace_id=trace_id,
    )

