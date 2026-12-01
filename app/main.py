"""Application factory. Run locally with:  fastapi dev app/main.py"""

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.logging import setup_logging
from app.db.session import Database
from app.services import users

logger = logging.getLogger("app")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    settings.validate_for_production()
    setup_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Startup: create shared resources once, not per request.
        app.state.db = Database(settings.database_url)
        if settings.first_superuser_email and settings.first_superuser_password:
            with app.state.db.session_factory() as session:
                users.ensure_superuser(
                    session, settings.first_superuser_email, settings.first_superuser_password.get_secret_value()
                )
        logger.info("startup complete", extra={"path": settings.api_prefix})
        yield
        # Shutdown: release connections.
        app.state.db.engine.dispose()

    app = FastAPI(
        title=settings.project_name,
        version="1.0.0",
        lifespan=lifespan,
        # Hide interactive docs in production; keep the OpenAPI schema available to internal tools if needed.
        docs_url=None if settings.environment == "production" else "/docs",
        redoc_url=None,
        openapi_url=None if settings.environment == "production" else f"{settings.api_prefix}/openapi.json",
    )
    app.dependency_overrides[get_settings] = lambda: settings  # one settings object everywhere

    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,  # never "*" together with credentials
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
        )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        """Adds an X-Request-ID header and logs one line per request."""
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": round((time.perf_counter() - start) * 1000, 1),
            },
        )
        return response

    @app.exception_handler(Exception)
    async def unhandled_error(request: Request, exc: Exception) -> JSONResponse:
        # Log the details, return a generic message: never leak stack traces to clients.
        logger.exception("unhandled error", extra={"path": request.url.path})
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    app.include_router(api_router, prefix=settings.api_prefix)
    return app


app = create_app()
