import logging
from contextlib import asynccontextmanager
from time import perf_counter
from typing import Annotated

from fastapi import Body, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .agent import run_chat
from .audit import AuditLog
from .config import Settings
from .docs import router as docs_router
from .engine_adapter import ReliabilityEngine, load_engine
from .llm_client import ModelClient, OpenAIChat
from .schemas import AnalysisResponse, AnalyzeRequest, ChatRequest, Check, Status, Task
from .tools import calculate

logger = logging.getLogger(__name__)
ANALYSIS_RESPONSES = {
    200: {"description": "Request processed. Check status in the response body for the analysis outcome."},
    422: {"model": AnalysisResponse},
}
WEIBULL_EXAMPLE = {
    "summary": "Weibull reliability at 500 hours",
    "value": {"task": Task.WEIBULL.value, "params": {"beta": 2, "eta": 1000, "t": 500, "unit": "h"}},
}
CHAT_EXAMPLE = {
    "summary": "Ask for a Weibull reliability calculation",
    "value": {"message": "Calculate Weibull reliability at 500 hours with beta=2 and eta=1000 hours."},
}


def create_app(settings: Settings | None = None, *, engine: ReliabilityEngine | None = None,
               llm: ModelClient | None = None) -> FastAPI:
    config = settings or Settings()
    key = config.llm_api_key.get_secret_value() if config.llm_api_key else None
    audit = AuditLog(config.audit_path, key)

    @asynccontextmanager
    async def lifespan(api: FastAPI):
        api.state.engine, api.state.engine_reason = (engine, None) if engine is not None else load_engine(config)
        own_client = OpenAIChat(config) if llm is None else None
        api.state.llm = own_client if own_client is not None else llm
        if api.state.engine_reason:
            logger.info("Reliability engine status %s", api.state.engine_reason)
        try:
            yield
        finally:
            if own_client is not None:
                own_client.close()

    api = FastAPI(title="ReliLab AI", version="0.1.0", lifespan=lifespan, docs_url=None)
    api.include_router(docs_router)
    api.add_middleware(
        CORSMiddleware, allow_origins=list(config.cors_origins),
        allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
    )

    def audit_response(request: Request, response: AnalysisResponse, start: float, *,
                       case_id: str | None = None, task: str | None = None,
                       inputs: dict | None = None) -> AnalysisResponse:
        is_chat = request.url.path == "/api/v1/agent/chat"
        active_engine = getattr(request.app.state, "engine", None)
        try:
            audit.record(
                response, case_id=case_id, task=task, model=config.llm_model if is_chat else None,
                engine_version=active_engine.version if active_engine is not None else None,
                inputs=inputs or {}, start=start,
            )
        except (OSError, ValueError, TypeError):
            logger.error("Audit write failed for trace %s", response.trace_id)
            return AnalysisResponse(
                status=Status.UNAVAILABLE, trace_id=response.trace_id, task=response.task,
                warnings=["The audit record could not be written."], failure_reason="audit_unavailable",
            )
        return response

    @api.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @api.exception_handler(RequestValidationError)
    async def bad_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        code = "invalid_json" if any(error["type"] == "json_invalid" for error in exc.errors()) else "invalid_request"
        response = AnalysisResponse(
            status=Status.INVALID, failure_reason=code,
            checks=[Check(code=code, status="fail", message="Send a JSON body matching the API schema.")],
        )
        response = audit_response(request, response, perf_counter())
        return JSONResponse(status_code=422, content=response.model_dump(mode="json"))

    @api.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception) -> JSONResponse:
        response = AnalysisResponse(
            status=Status.UNAVAILABLE, failure_reason="internal_error",
            warnings=["The backend could not complete the request."],
        )
        logger.error("Unhandled backend error for trace %s (%s)", response.trace_id, type(exc).__name__)
        response = audit_response(request, response, perf_counter())
        return JSONResponse(status_code=500, content=response.model_dump(mode="json"))

    @api.post("/api/v1/analyze", response_model=AnalysisResponse, responses=ANALYSIS_RESPONSES)
    def analyze(
        payload: Annotated[AnalyzeRequest, Body(openapi_examples={"weibull": WEIBULL_EXAMPLE})],
        request: Request,
    ) -> AnalysisResponse:
        """Submit calculation parameters. After Execute, find the numbers in result when status is ok."""
        start = perf_counter()
        response = calculate(AnalysisResponse(status=Status.UNAVAILABLE), payload.task, payload.params,
                             request.app.state.engine, request.app.state.engine_reason, payload.dataset_id)
        inputs = {"params": payload.params, "dataset_id": payload.dataset_id}
        return audit_response(request, response, start, case_id=payload.case_id, task=payload.task, inputs=inputs)

    @api.post("/api/v1/agent/chat", response_model=AnalysisResponse, responses=ANALYSIS_RESPONSES)
    def chat(
        payload: Annotated[ChatRequest, Body(openapi_examples={"weibull": CHAT_EXAMPLE})],
        request: Request,
    ) -> AnalysisResponse:
        """After Execute, read explanation in the server response. If status is needs_info, read question."""
        start = perf_counter()
        inputs: dict = {}
        response = run_chat(payload, AnalysisResponse(status=Status.UNAVAILABLE), request.app.state.llm,
                            request.app.state.engine, request.app.state.engine_reason, inputs)
        return audit_response(request, response, start, case_id=payload.case_id, inputs=inputs)

    return api


app = create_app()
