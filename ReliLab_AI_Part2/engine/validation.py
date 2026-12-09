"""Validation helpers used before any numerical work is performed."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from .response import EngineError


def canonicalize_theta_aliases(value: Any) -> Any:
    """Recursively map the legacy eta field names to canonical theta fields."""

    if isinstance(value, Mapping):
        canonical: dict[str, Any] = {}
        legacy_theta_h = value.get("eta_h")
        legacy_theta = value.get("eta")
        for key, item in value.items():
            if key in {"eta", "eta_h"}:
                continue
            canonical[key] = canonicalize_theta_aliases(item)
        if "theta_h" not in canonical:
            if legacy_theta_h is not None:
                canonical["theta_h"] = legacy_theta_h
            elif legacy_theta is not None:
                canonical["theta_h"] = legacy_theta
        return canonical
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return [canonicalize_theta_aliases(item) for item in value]
    return value


def require_fields(
    payload: Mapping[str, Any],
    fields: Sequence[str],
    *,
    reason: str = "required_fields_missing",
    formula_ids: list[str] | None = None,
) -> None:
    missing = [field for field in fields if field not in payload or payload[field] is None]
    if missing:
        raise EngineError(
            "needs_info",
            reason,
            required=missing,
            message=f"Missing required fields: {', '.join(missing)}",
            formula_ids=formula_ids or [],
        )


def as_number(value: Any, field_name: str, *, formula_ids: list[str] | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EngineError(
            "invalid",
            f"{field_name}_must_be_numeric",
            field_name=field_name,
            invalid_value=value,
            formula_ids=formula_ids or [],
        )
    number = float(value)
    if not math.isfinite(number):
        raise EngineError(
            "invalid",
            f"{field_name}_must_be_finite",
            field_name=field_name,
            invalid_value=str(value),
            formula_ids=formula_ids or [],
        )
    return number


def positive(
    value: Any,
    field_name: str,
    *,
    reason: str | None = None,
    formula_ids: list[str] | None = None,
) -> float:
    number = as_number(value, field_name, formula_ids=formula_ids)
    if number <= 0:
        raise EngineError(
            "invalid",
            reason or f"{field_name}_must_be_positive",
            field_name=field_name,
            invalid_value=value,
            formula_ids=formula_ids or [],
        )
    return number


def nonnegative(
    value: Any,
    field_name: str,
    *,
    reason: str | None = None,
    formula_ids: list[str] | None = None,
) -> float:
    number = as_number(value, field_name, formula_ids=formula_ids)
    if number < 0:
        raise EngineError(
            "invalid",
            reason or f"{field_name}_must_be_nonnegative",
            field_name=field_name,
            invalid_value=value,
            formula_ids=formula_ids or [],
        )
    return number


def probability(
    value: Any,
    field_name: str,
    *,
    allow_zero: bool = True,
    allow_one: bool = True,
    reason: str | None = None,
    formula_ids: list[str] | None = None,
) -> float:
    number = as_number(value, field_name, formula_ids=formula_ids)
    lower_ok = number >= 0 if allow_zero else number > 0
    upper_ok = number <= 1 if allow_one else number < 1
    if not (lower_ok and upper_ok):
        raise EngineError(
            "invalid",
            reason or "reliability_must_be_between_0_and_1",
            field_name=field_name,
            invalid_value=value,
            formula_ids=formula_ids or [],
        )
    return number


def integer_at_least(
    value: Any,
    field_name: str,
    minimum: int,
    *,
    formula_ids: list[str] | None = None,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise EngineError(
            "invalid",
            f"{field_name}_must_be_integer",
            field_name=field_name,
            invalid_value=value,
            formula_ids=formula_ids or [],
        )
    if value < minimum:
        raise EngineError(
            "invalid",
            f"{field_name}_must_be_at_least_{minimum}",
            field_name=field_name,
            invalid_value=value,
            formula_ids=formula_ids or [],
        )
    return value


def finite_result(value: float, reason: str = "numeric_result_not_finite") -> float:
    if not math.isfinite(value):
        raise EngineError("unavailable", reason)
    return value

