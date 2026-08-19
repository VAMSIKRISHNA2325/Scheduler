"""Request identifier, size guard and access-log middleware."""

from __future__ import annotations

import logging
import time
from uuid import UUID, uuid4

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse, Response

from app.core.errors import AppError, error_payload

logger = logging.getLogger("scheduler.http")


def normalize_request_id(value: str | None) -> str:
    if value:
        try:
            return str(UUID(value))
        except ValueError:
            pass
    return str(uuid4())


class RequestContextMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: object, max_request_bytes: int) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self.max_request_bytes = max_request_bytes

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        started = time.perf_counter()
        request_id = normalize_request_id(request.headers.get("X-Request-ID"))
        request.state.request_id = request_id
        content_length = request.headers.get("content-length")
        if (
            content_length
            and content_length.isdigit()
            and int(content_length) > self.max_request_bytes
        ):
            error = AppError(
                code="REQUEST_TOO_LARGE",
                message="The request body exceeds the configured limit.",
                status_code=413,
            )
            response: Response = JSONResponse(
                status_code=error.status_code,
                content=error_payload(error, request_id),
                headers={"X-Request-ID": request_id},
            )
            self._secure(response)
            return response

        body = await request.body()
        if len(body) > self.max_request_bytes:
            error = AppError(
                code="REQUEST_TOO_LARGE",
                message="The request body exceeds the configured limit.",
                status_code=413,
            )
            response = JSONResponse(
                status_code=error.status_code,
                content=error_payload(error, request_id),
                headers={"X-Request-ID": request_id},
            )
            self._secure(response)
            return response

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        self._secure(response)
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        logger.info(
            "request_complete",
            extra={
                "request_id": request_id,
                "route": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    @staticmethod
    def _secure(response: Response) -> None:
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
