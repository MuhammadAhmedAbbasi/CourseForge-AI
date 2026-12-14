import asyncio
import logging
from threading import BoundedSemaphore
from time import perf_counter
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app import __version__
from app.api.courses import router as courses_router
from app.api.imports import router as imports_router
from app.api.ingestions import router as ingestions_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db import check_database
from app.schemas.api import ReadyResponse
from app.services import DatabaseUnavailable, DomainError


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: Literal["courseforge-api"] = "courseforge-api"
    version: str = __version__
    scope: Literal["process"] = "process"


class Capabilities(BaseModel):
    persistence: bool = True
    orchestration: bool = False
    execution: bool = False


class SystemInfoResponse(BaseModel):
    name: str = "CourseForge AI"
    version: str = __version__
    api_version: str = "v1"
    schema_version: str = "1.0"
    environment: str
    capabilities: Capabilities = Capabilities()


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


def error_response(request: Request, status: int, code: str, message: str) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorDetail(code=code, message=message, request_id=request.state.request_id)
    )
    return JSONResponse(status_code=status, content=body.model_dump())


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    logger = logging.getLogger("courseforge.http")
    app = FastAPI(
        title="CourseForge AI API",
        version=__version__,
        docs_url="/api/v1/docs",
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
        responses={
            422: {"model": ErrorResponse, "description": "Invalid request"},
            500: {"model": ErrorResponse, "description": "Internal error"},
        },
    )
    app.state.settings = settings
    app.state.ingestion_extraction_limiter = BoundedSemaphore(
        settings.ingestion_processing_concurrency
    )
    app.state.ingestion_api_semaphore = asyncio.Semaphore(settings.ingestion_api_concurrency)
    app.state.import_scan_limiter = BoundedSemaphore(settings.ingestion_processing_concurrency)
    app.state.import_operation_limiter = BoundedSemaphore(settings.ingestion_api_concurrency)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        # Generate correlation IDs locally; do not trust arbitrary incoming log values.
        request.state.request_id = str(uuid4())
        started = perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.error("unhandled_request_error", extra={"request_id": request.state.request_id})
            response = error_response(request, 500, "internal_error", "An internal error occurred")
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        logger.info(
            "request_completed",
            extra={
                "request_id": request.state.request_id,
                "method": request.method,
                "status": response.status_code,
                "duration_ms": round((perf_counter() - started) * 1000, 2),
            },
        )
        return response

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        # Never echo arbitrary exception details (which may include private input).
        messages = {
            404: "Endpoint not found",
            405: "Method not allowed",
            503: "Database is unavailable",
        }
        response = error_response(
            request,
            exc.status_code,
            "database_unavailable" if exc.status_code == 503 else f"http_{exc.status_code}",
            messages.get(exc.status_code, "Request could not be processed"),
        )
        if exc.headers:
            response.headers.update(exc.headers)
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return error_response(request, 422, "validation_error", "Request validation failed")

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        return error_response(request, exc.status_code, exc.code, exc.message)

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError):
        logger.error("database_request_error", extra={"request_id": request.state.request_id})
        return error_response(request, 503, "database_unavailable", "Database is unavailable")

    # Outermost application middleware keeps CORS headers on safe error responses too.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Accept", "Content-Type"],
        expose_headers=["X-Request-ID"],
    )
    router = APIRouter(prefix="/api/v1")

    @router.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        """Process liveness only; does not assert database or model-provider readiness."""
        return HealthResponse()

    @router.get("/system/info", response_model=SystemInfoResponse, tags=["system"])
    def system_info() -> SystemInfoResponse:
        """Public build metadata; excludes secrets, paths, hostnames, and connection URLs."""
        return SystemInfoResponse(environment=settings.environment)

    app.include_router(router)
    app.include_router(courses_router)
    app.include_router(ingestions_router)
    app.include_router(imports_router)

    @app.get("/api/v1/ready", response_model=ReadyResponse, tags=["system"])
    def ready() -> ReadyResponse:
        try:
            check_database()
        except (RuntimeError, SQLAlchemyError) as exc:
            raise DatabaseUnavailable("Database is unavailable") from exc
        return ReadyResponse(status="ready", database="ok")

    return app


app = create_app()
