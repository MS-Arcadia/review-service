"""The error taxonomy and RFC 7807 problem-document rendering for review-service.

The domain and application layers raise ``AppError`` subclasses (or a plain factory
call); the HTTP edge is the only place that turns one into a problem+json response.
"""

from __future__ import annotations

import uuid
from enum import Enum

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.core.logging import logger


class Code(str, Enum):
    INVALID_ARGUMENT = "INVALID_ARGUMENT"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    NOT_FOUND = "NOT_FOUND"
    ALREADY_EXISTS = "ALREADY_EXISTS"
    CONFLICT = "CONFLICT"
    FAILED_PRECONDITION = "FAILED_PRECONDITION"
    INTERNAL = "INTERNAL"


_HTTP_STATUS: dict[Code, int] = {
    Code.INVALID_ARGUMENT: 400,
    Code.UNAUTHENTICATED: 401,
    Code.PERMISSION_DENIED: 403,
    Code.NOT_FOUND: 404,
    Code.ALREADY_EXISTS: 409,
    Code.CONFLICT: 409,
    Code.FAILED_PRECONDITION: 422,
    Code.INTERNAL: 500,
}


class AppError(Exception):
    """A business failure with a stable, machine-readable ``reason``."""

    def __init__(
        self,
        code: Code,
        message: str,
        *,
        reason: str = "",
        details: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.reason = reason
        self.details = details or {}

    @property
    def http_status(self) -> int:
        return _HTTP_STATUS.get(self.code, 500)

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


def _factory(code: Code):
    def make(message: str, *, reason: str = "", **details: object) -> AppError:
        return AppError(code, message, reason=reason, details=details or None)

    return make


invalid_argument = _factory(Code.INVALID_ARGUMENT)
unauthenticated = _factory(Code.UNAUTHENTICATED)
permission_denied = _factory(Code.PERMISSION_DENIED)
not_found = _factory(Code.NOT_FOUND)
already_exists = _factory(Code.ALREADY_EXISTS)
conflict = _factory(Code.CONFLICT)
failed_precondition = _factory(Code.FAILED_PRECONDITION)
internal = _factory(Code.INTERNAL)


# ---- specific, stable business reasons used across review-service routes ----


def already_reacted(message: str = "you already reacted to this review") -> AppError:
    return conflict(message, reason="ALREADY_REACTED")


def review_not_found(review_id: str) -> AppError:
    return not_found(f"review {review_id} was not found", reason="REVIEW_NOT_FOUND")


def report_not_found(report_id: str) -> AppError:
    return not_found(f"report {report_id} was not found", reason="REPORT_NOT_FOUND")


def not_author(message: str = "you may only modify your own review") -> AppError:
    return permission_denied(message, reason="NOT_AUTHOR")


def word_limit_exceeded(limit: int) -> AppError:
    return invalid_argument(
        f"review text exceeds the {limit}-word limit", reason="WORD_LIMIT_EXCEEDED"
    )


def not_owner(message: str = "user does not own this game") -> AppError:
    return permission_denied(message, reason="NOT_OWNER")


def problem(
    status: int,
    title: str,
    detail: str,
    *,
    reason: str = "",
    details: dict[str, object] | None = None,
    trace_id: str = "",
) -> JSONResponse:
    body: dict[str, object] = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "detail": detail,
    }
    if reason:
        body["reason"] = reason
    if details:
        body["details"] = details
    body["trace_id"] = trace_id or str(uuid.uuid4())
    return JSONResponse(
        status_code=status, content=body, media_type="application/problem+json"
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        if exc.code is Code.INTERNAL:
            logger.error(f"unhandled internal error: {exc.message}", exc_info=True)
        else:
            logger.info(f"request rejected: {exc.code} ({exc.reason}): {exc.message}")
        return problem(
            exc.http_status,
            str(exc.code),
            exc.message,
            reason=exc.reason,
            details=exc.details or None,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        fields = [
            {
                "field": ".".join(str(p) for p in err.get("loc", ())[1:]),
                "message": err.get("msg", ""),
            }
            for err in exc.errors()
        ]
        return problem(
            400,
            str(Code.INVALID_ARGUMENT),
            "the request body or parameters are not valid",
            reason="VALIDATION_FAILED",
            details={"errors": fields},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return problem(exc.status_code, "HTTP_ERROR", str(exc.detail))

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.error(f"unhandled exception: {exc}", exc_info=True)
        return problem(500, str(Code.INTERNAL), "the request could not be completed")
