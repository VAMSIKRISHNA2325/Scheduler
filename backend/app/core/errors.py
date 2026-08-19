"""Stable application errors and FastAPI exception mapping."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("scheduler.errors")


@dataclass(slots=True)
class AppError(Exception):
    code: str
    message: str
    status_code: int
    details: dict[str, Any] = field(default_factory=dict)


class AuthenticationError(AppError):
    def __init__(self, code: str = "UNAUTHORIZED", message: str = "Authentication is required."):
        super().__init__(code=code, message=message, status_code=401)


class ForbiddenError(AppError):
    def __init__(self) -> None:
        super().__init__(
            code="FORBIDDEN",
            message="You do not have permission to perform this action.",
            status_code=403,
        )


class DependencyUnavailableError(AppError):
    def __init__(self, dependency: str):
        super().__init__(
            code="DEPENDENCY_UNAVAILABLE",
            message=f"The {dependency} dependency is unavailable.",
            status_code=503,
            details={"dependency": dependency},
        )


def error_payload(error: AppError, request_id: str) -> dict[str, Any]:
    return {
        "error": {
            "code": error.code,
            "message": error.message,
            "requestId": request_id,
            "details": error.details,
        }
    }


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "unknown")
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(exc, request_id),
            headers={"X-Request-ID": request_id},
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "unknown")
        validation_errors = [
            {
                "location": list(item["loc"]),
                "message": item["msg"],
                "type": item["type"],
            }
            for item in exc.errors()
        ]
        error = AppError(
            code="VALIDATION_ERROR",
            message="The request contains invalid fields.",
            status_code=422,
            details={"errors": validation_errors},
        )
        return JSONResponse(
            status_code=error.status_code,
            content=error_payload(error, request_id),
            headers={"X-Request-ID": request_id},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "unknown")
        logger.exception("unhandled_request_error", extra={"request_id": request_id})
        error = AppError(
            code="INTERNAL_ERROR",
            message="The request could not be completed.",
            status_code=500,
        )
        return JSONResponse(
            status_code=error.status_code,
            content=error_payload(error, request_id),
            headers={"X-Request-ID": request_id},
        )
