"""Standard response and error contracts for the reliability engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4


ENGINE_VERSION = "0.1.1"
ALLOWED_STATUSES = {"ok", "needs_info", "invalid", "unavailable"}


@dataclass
class EngineError(Exception):
    """A controlled engine failure that can be serialized by the API layer."""

    status: str
    reason: str
    field_name: str | None = None
    invalid_value: Any = None
    required: list[str] = field(default_factory=list)
    message: str | None = None
    formula_ids: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.status not in {"needs_info", "invalid", "unavailable"}:
            raise ValueError(f"Unsupported error status: {self.status}")
        super().__init__(self.message or self.reason)


def make_response(
    status: str,
    result: dict[str, Any] | None = None,
    *,
    assumptions: list[str] | None = None,
    warnings: list[str] | None = None,
    checks: dict[str, Any] | None = None,
    formula_ids: list[str] | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Create the response shape shared by the backend and frontend."""

    if status not in ALLOWED_STATUSES:
        raise ValueError(f"Unsupported response status: {status}")
    return {
        "status": status,
        "result": result or {},
        "assumptions": assumptions or [],
        "warnings": warnings or [],
        "checks": checks or {},
        "formula_ids": formula_ids or [],
        "trace_id": trace_id or f"engine-{uuid4().hex}",
        "engine_version": ENGINE_VERSION,
    }


def success(
    result: dict[str, Any],
    *,
    assumptions: list[str] | None = None,
    warnings: list[str] | None = None,
    checks: dict[str, Any] | None = None,
    formula_ids: list[str] | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    return make_response(
        "ok",
        result,
        assumptions=assumptions,
        warnings=warnings,
        checks=checks,
        formula_ids=formula_ids,
        trace_id=trace_id,
    )


def error_response(error: EngineError, *, trace_id: str | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"reason": error.reason}
    if error.field_name:
        result["field"] = error.field_name
    if error.invalid_value is not None:
        result["invalid_value"] = error.invalid_value
    if error.required:
        result["required"] = error.required
    checks = {
        "input_valid": False,
        "reason_code": error.reason,
    }
    return make_response(
        error.status,
        result,
        warnings=[error.message] if error.message and error.message != error.reason else [],
        checks=checks,
        formula_ids=error.formula_ids,
        trace_id=trace_id,
    )

