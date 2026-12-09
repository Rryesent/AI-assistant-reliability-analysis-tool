from enum import StrEnum
from typing import Annotated, Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class Task(StrEnum):
    EXPONENTIAL = "exponential_reliability"
    WEIBULL = "weibull_reliability"
    SERIES = "series_system_reliability"
    PARALLEL = "parallel_system_reliability"

    @property
    def is_system(self) -> bool:
        return self in (Task.SERIES, Task.PARALLEL)


class Status(StrEnum):
    OK = "ok"
    NEEDS_INFO = "needs_info"
    INVALID = "invalid"
    UNAVAILABLE = "unavailable"


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


CaseID = Annotated[str, StringConstraints(min_length=1, max_length=100)]
UserText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]


class AnalyzeRequest(RequestModel):
    task: str = Field(min_length=1, max_length=64)
    params: dict[str, Any] = Field(default_factory=dict)
    dataset_id: CaseID | None = None
    case_id: CaseID | None = None


class ChatRequest(RequestModel):
    message: UserText
    history: list[UserText] = Field(default_factory=list, max_length=8)
    case_id: CaseID | None = None


class Check(BaseModel):
    code: str
    status: Literal["pass", "fail", "pending"]
    message: str
    fields: list[str] = Field(default_factory=list)


class PublishedResult(BaseModel):
    reliability: float
    failure_probability: float
    t: float
    unit: str
    simulated: bool
    engine_version: str


class ChartData(BaseModel):
    unit: str
    t: list[float]
    reliability: list[float]


class EmptyChart(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AnalysisResponse(BaseModel):
    status: Status
    result: PublishedResult | None = None
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    checks: list[Check] = Field(default_factory=list)
    chart_data: ChartData | EmptyChart = Field(default_factory=EmptyChart)
    trace_id: str = Field(default_factory=lambda: str(uuid4()))
    task: Task | None = None
    question: str | None = None
    explanation: str | None = None
    failure_reason: str | None = None
