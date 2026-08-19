"""FastAPI application factory; no schema mutation or eager database connection."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.health import live, ready, version
from app.api.v1.router import router as api_v1_router
from app.core.config import Settings
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.core.request_id import RequestContextMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or Settings()
    configure_logging()
    application = FastAPI(
        title="Human-Centric Production Scheduler API",
        version=resolved.app_version,
        docs_url="/docs" if resolved.app_env != "production" else None,
        redoc_url=None,
    )
    application.state.settings = resolved
    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins,
        allow_origin_regex=resolved.frontend_origin_regex,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Request-ID",
            "Idempotency-Key",
            "X-Expected-Version",
        ],
        expose_headers=["X-Request-ID"],
    )
    application.add_middleware(
        RequestContextMiddleware,
        max_request_bytes=resolved.api_max_request_bytes,
    )
    install_error_handlers(application)
    application.include_router(api_v1_router, prefix=resolved.api_prefix)
    application.add_api_route("/health", live, methods=["GET"], include_in_schema=False)
    application.add_api_route("/ready", ready, methods=["GET"], include_in_schema=False)
    application.add_api_route("/version", version, methods=["GET"], include_in_schema=False)
    return application


app = create_app()
