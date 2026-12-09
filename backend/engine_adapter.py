from dataclasses import dataclass
from importlib import import_module
from typing import Any, Protocol

from .config import Settings
from .schemas import Task


@dataclass(frozen=True)
class EngineResult:
    reliability: float
    failure_probability: float
    # Each point uses the normalized mission time unit passed in params.
    curve: tuple[tuple[float, float], ...] = ()


class ReliabilityEngine(Protocol):
    version: str

    def compute(self, task: Task, params: dict[str, Any]) -> EngineResult: ...


class EngineUnavailable(Exception):
    """The configured engine cannot perform this calculation."""


class BenchmarkMockEngine:
    """A recorded fixture used to exercise the integration in demo mode."""

    version = "benchmark-mock-1"
    simulated = True

    def compute(self, task: Task, params: dict[str, Any]) -> EngineResult:
        if task != Task.WEIBULL or params != {"beta": 2, "eta": 1000, "t": 500, "unit": "h"}:
            raise EngineUnavailable("demo_fixture_only")
        return EngineResult(0.778800783, 0.221199217, ((0, 1), (500, 0.778800783)))


def load_engine(settings: Settings) -> tuple[ReliabilityEngine | None, str | None]:
    if not settings.engine_factory:
        if settings.mode == "demo":
            return BenchmarkMockEngine(), None
        return None, "engine_not_configured"
    try:
        # This entry point comes from trusted deployment configuration.
        module_name, factory_name = settings.engine_factory.split(":", 1)
        factory = getattr(import_module(module_name), factory_name)
        engine = factory()
        if not isinstance(engine.version, str) or not engine.version or not callable(engine.compute):
            raise TypeError
        if settings.mode == "production" and getattr(engine, "simulated", False) is True:
            return None, "simulated_engine_blocked"
        return engine, None
    except Exception:
        return None, "engine_load_failed"
