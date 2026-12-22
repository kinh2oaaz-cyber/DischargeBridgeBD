"""Centralized error handling.

Every error response uses a stable shape the frontend can rely on:

    { "detail": "Human readable message", "code": "OPTIONAL_MACHINE_CODE" }

Validation failures (422) additionally include ``fields`` with per-field
messages so forms can show inline errors.
"""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("dischargebridge.errors")


class AppError(Exception):
    """Application error carrying an HTTP status and machine-readable code."""

    def __init__(self, status_code: int, detail: str, code: str | None = None):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.code = code


def not_found(detail: str = "Resource not found") -> AppError:
    return AppError(status.HTTP_404_NOT_FOUND, detail, code="not_found")


def forbidden(detail: str = "You do not have permission to perform this action") -> AppError:
    return AppError(status.HTTP_403_FORBIDDEN, detail, code="forbidden")


def unauthorized(detail: str = "Authentication required") -> AppError:
    return AppError(status.HTTP_401_UNAUTHORIZED, detail, code="unauthorized")


def bad_request(detail: str, code: str = "bad_request") -> AppError:
    return AppError(status.HTTP_400_BAD_REQUEST, detail, code=code)


def conflict(detail: str, code: str = "conflict") -> AppError:
    return AppError(status.HTTP_409_CONFLICT, detail, code=code)


def _envelope(detail: str, code: str | None = None, **extra) -> dict:
    payload: dict = {"detail": detail}
    if code:
        payload["code"] = code
    payload.update(extra)
    return payload


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(exc.detail, exc.code),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(detail),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields: dict[str, list[str]] = {}
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
            fields.setdefault(loc or "_", []).append(err.get("msg", "Invalid value"))
        first = next(iter(fields.values())) if fields else ["Invalid request"]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_envelope(first[0], code="validation_error", fields=fields),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        # Log the traceback server-side; never leak internals to the client.
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        logger.exception("Unhandled error (request_id=%s path=%s)", request_id, request.url.path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_envelope("An unexpected error occurred. Please try again.", code="internal_error"),
        )
