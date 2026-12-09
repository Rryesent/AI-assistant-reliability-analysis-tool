import json
import math
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Any

from .schemas import AnalysisResponse

SECRET_FIELDS = {"apikey", "authorization", "accesstoken", "token", "secret", "password"}


def _secret_field(key: str) -> bool:
    normalized = "".join(char for char in key.lower() if char.isalnum())
    return normalized in SECRET_FIELDS or normalized.endswith("apikey")


def _redact(value: Any, api_key: str | None, depth: int = 0) -> Any:
    if depth > 12:
        return "[truncated]"
    if isinstance(value, dict):
        return {
            _redact(key, api_key, depth + 1): _redact(item, api_key, depth + 1)
            for key, item in value.items()
            if not _secret_field(key)
        }
    if isinstance(value, (list, tuple)):
        return [_redact(item, api_key, depth + 1) for item in value]
    if isinstance(value, str) and api_key:
        return value.replace(api_key, "[redacted]")
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


class AuditLog:
    def __init__(self, path: Path, api_key: str | None):
        self.path = path
        self._api_key = api_key
        self._lock = Lock()

    def record(self, response: AnalysisResponse, *, case_id: str | None, task: str | None,
               model: str | None, engine_version: str | None, inputs: dict, start: float) -> None:
        entry = {
            "trace_id": response.trace_id,
            "case_id": case_id or response.trace_id,
            "timestamp": datetime.now(UTC).isoformat(),
            "model": model,
            "engine_version": engine_version,
            "task": response.task or task,
            "input_parameters": inputs,
            "output": {
                "result": response.result.model_dump() if response.result else None,
                "chart_data": response.model_dump(mode="json")["chart_data"],
                "explanation": response.explanation,
                "question": response.question,
            },
            "status": response.status,
            "latency_ms": round((perf_counter() - start) * 1000, 3),
            "checks": [check.model_dump() for check in response.checks],
            "warnings": response.warnings,
            "failure_reason": response.failure_reason,
        }
        line = json.dumps(_redact(entry, self._api_key), ensure_ascii=False, allow_nan=False)
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(line + "\n")
