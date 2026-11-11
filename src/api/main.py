"""
FastAPI application entrypoint for GraphTrace AI.

Configures application lifecycle, CORS policy, centralized error handling,
request logging middleware, and API v1 route mounting.
"""

from contextlib import asynccontextmanager
import logging
from pathlib import Path
import time
from typing import AsyncGenerator

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from src import __version__
from src.infrastructure.security import PathSecurityError
from src.services.zip_extractor import ZipExtractionError
from src.integrations.neo4j.driver import GraphConnectionError
from src.integrations.neo4j.repository import GraphQueryError
from src.api.dependencies import get_driver_factory, reset_driver_factory
from src.api.routes import api_v1_router
from src.api.schemas.response import ErrorResponse

logger = logging.getLogger("graphtrace.api")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Manage application lifecycle: initialize connection pools on startup,
    and release resources gracefully on shutdown.
    """
    logger.info("Initializing GraphTrace AI API backend...")
    try:
        factory = get_driver_factory()
        factory.verify_connectivity()
        logger.info(
            "Connected to Neo4j instance at %s (database: %s)",
            factory.config.sanitized_uri,
            factory.config.database,
        )

        # Idempotent startup reconciliation: check for abandoned staging or inconsistent snapshots
        try:
            from src.api.dependencies import get_source_store
            from src.integrations.neo4j.repository import Neo4jRepository
            from src.graph.graph_writer import GraphWriter
            from src.graph.graph_reader import GraphReader

            source_store = get_source_store()
            repo = Neo4jRepository(factory)
            reader = GraphReader(repo)
            writer = GraphWriter(repo)

            recon = source_store.reconcile_on_startup(reader=reader, writer=writer)
            if recon["cleaned_staging_count"] > 0 or recon["cleaned_orphaned_dirs_count"] > 0 or recon["marked_failed_snapshots_count"] > 0:
                logger.info(
                    "Startup reconciliation: cleaned %d staging dirs, %d orphaned dirs, marked %d inconsistent snapshots failed.",
                    recon["cleaned_staging_count"],
                    recon["cleaned_orphaned_dirs_count"],
                    recon["marked_failed_snapshots_count"],
                )
        except Exception as recon_err:
            logger.debug("Startup reconciliation completed with note: %s", recon_err)

    except Exception as e:
        logger.warning(
            "Neo4j connectivity verification failed during startup: %s. System running in degraded mode.",
            e,
        )
        # Attempt local-only staging directory cleanup in offline mode
        try:
            from src.api.dependencies import get_source_store
            get_source_store().reconcile_on_startup(reader=None, writer=None)
        except Exception:
            pass
    yield
    logger.info("Shutting down GraphTrace AI API backend...")
    reset_driver_factory()
    logger.info("Neo4j driver connection pool released.")


def create_app() -> FastAPI:
    """
    Factory function to instantiate and configure the FastAPI application.

    Purpose:
        Construct fully configured FastAPI application with middleware, routes, and error handlers.
    Arguments:
        None.
    Return Value:
        Configured FastAPI application instance.
    Exceptions Raised:
        None.
    Preconditions:
        None.
    Postconditions:
        Returns ready-to-serve application instance.
    """
    application = FastAPI(
        title="GraphTrace AI — Codebase Knowledge Graph API",
        description=(
            "Production-oriented local REST API exposing repository ingestion, "
            "Tree-sitter AST parsing, snapshot-wide entity resolution, "
            "Neo4j knowledge graph persistence, and multi-hop dependency intelligence."
        ),
        version=__version__,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # Restrict CORS explicitly to local development ports (no wildcard with credentials)
    allowed_origins = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    # Cache-Control middleware for development static frontend assets
    @application.middleware("http")
    async def static_cache_control_middleware(request: Request, call_next):
        response = await call_next(request)
        if not request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response

    # Request timing and logging middleware
    @application.middleware("http")
    async def request_logging_middleware(request: Request, call_next):
        start_time = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - start_time) * 1000
        logger.info(
            "%s %s -> %d (%.2f ms)",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response

    # Centralized exception handlers
    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        payload = ErrorResponse(
            error="HTTPException",
            detail=str(exc.detail),
            code=f"HTTP_{exc.status_code}",
        )
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        payload = ErrorResponse(
            error="ValidationError",
            detail=str(exc),
            code="REQUEST_VALIDATION_ERROR",
        )
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content=payload.model_dump())

    @application.exception_handler(PathSecurityError)
    async def path_security_handler(request: Request, exc: PathSecurityError):
        logger.warning("Path traversal or security violation: %s", exc)
        payload = ErrorResponse(
            error="PathSecurityError",
            detail=str(exc),
            code="PATH_SECURITY_VIOLATION",
        )
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=payload.model_dump())

    @application.exception_handler(ZipExtractionError)
    async def zip_extraction_handler(request: Request, exc: ZipExtractionError):
        logger.warning("Zip extraction error: %s", exc)
        payload = ErrorResponse(
            error="ZipExtractionError",
            detail=str(exc),
            code="ZIP_EXTRACTION_ERROR",
            raw_entry_count=exc.raw_entry_count,
            accepted_file_count=exc.accepted_file_count,
            max_archive_entries=exc.max_archive_entries,
            max_accepted_files=exc.max_accepted_files,
            ignored_by_reason=exc.ignored_by_reason,
            recommendation=exc.recommendation,
        )
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=payload.model_dump())

    @application.exception_handler(GraphConnectionError)
    async def graph_connection_handler(request: Request, exc: GraphConnectionError):
        logger.error("Neo4j database connection failure: %s", exc)
        payload = ErrorResponse(
            error="GraphConnectionError",
            detail="Knowledge graph database is unreachable. Check local Neo4j status.",
            code="DATABASE_UNAVAILABLE",
        )
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=payload.model_dump())

    @application.exception_handler(GraphQueryError)
    async def graph_query_handler(request: Request, exc: GraphQueryError):
        logger.error("Neo4j database query execution error: %s", exc)
        payload = ErrorResponse(
            error="GraphQueryError",
            detail=str(exc),
            code="DATABASE_QUERY_ERROR",
        )
        return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content=payload.model_dump())

    @application.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError):
        payload = ErrorResponse(
            error="ValueError",
            detail=str(exc),
            code="INVALID_ARGUMENT",
        )
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=payload.model_dump())

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled server exception: %s", exc)
        payload = ErrorResponse(
            error="InternalServerError",
            detail="An unexpected internal server error occurred.",
            code="INTERNAL_SERVER_ERROR",
        )
        return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content=payload.model_dump())

    # Mount API v1 router
    application.include_router(api_v1_router)

    # Mount static frontend files if public directory exists
    public_dir = Path(__file__).resolve().parent.parent.parent / "public"
    if public_dir.exists():
        application.mount("/", StaticFiles(directory=str(public_dir), html=True), name="static")

    return application


app = create_app()
