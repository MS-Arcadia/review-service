import time
import uuid
from typing import Optional
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from src.core.logging import correlation_id_var, logger

_QUIET_PATHS = frozenset({"/livez", "/readyz", "/healthz", "/metrics"})


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    HEADER_NAME = "X-Correlation-ID"
    RESPONSE_HEADER = "X-Correlation-ID"

    async def dispatch(self, request: Request, call_next) -> Response:
        correlation_id = self._get_or_generate_correlation_id(request)

        # No `finally: correlation_id_var.reset(...)` — there used to be one, and it ran
        # as an unhandled exception unwound through this frame, before the exception
        # reached install_error_handlers's catch-all `Exception` handler. Starlette pulls
        # a handler registered for `Exception` out into ServerErrorMiddleware, which sits
        # outside every user middleware including this one — so by the time that handler
        # logged "unhandled exception" and built the 500 response, the id this request
        # arrived with was already gone. The `except` block below, which logs "Request
        # failed" from inside this same frame, always had it correctly — which is what
        # made the gap easy to miss: one of the two lines for a failing request was right.
        #
        # Not resetting costs nothing: uvicorn gives every request its own asyncio Task,
        # so this ContextVar can never leak from one request into another regardless.
        correlation_id_var.set(correlation_id)

        request.state.correlation_id = correlation_id

        logger.debug(f"Processing request: {request.method} {request.url.path}")

        started = time.perf_counter()
        try:
            response = await call_next(request)

            response.headers[self.RESPONSE_HEADER] = correlation_id

            # INFO, not DEBUG. This is the service's only access line, and at
            # production log level a DEBUG one is never emitted — which left the
            # platform's log stream with uvicorn's plain-text line for this
            # service and nothing carrying a correlation id.
            #
            # Probe paths are excluded: kubelet hits them several times a minute
            # and they say nothing about the platform.
            if request.url.path not in _QUIET_PATHS:
                logger.info(
                    "request",
                    extra={
                        "method": request.method,
                        "path": request.url.path,
                        "status": response.status_code,
                        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    },
                )

            return response

        except Exception as e:
            logger.error(
                f"Request failed: {request.method} {request.url.path} "
                f"→ {type(e).__name__}: {str(e)}",
                exc_info=True,
            )
            raise

    def _get_or_generate_correlation_id(self, request: Request) -> str:
        correlation_id = request.headers.get(self.HEADER_NAME)

        if correlation_id:
            try:
                uuid.UUID(correlation_id)
                return correlation_id
            except ValueError:
                logger.warning(
                    f"Invalid correlation ID format: {correlation_id}, generating new one"
                )

        return str(uuid.uuid4())


def get_correlation_id() -> Optional[str]:
    return correlation_id_var.get()


def propagate_correlation_id(headers: dict) -> dict:
    corr_id = get_correlation_id()
    if corr_id:
        headers["X-Correlation-ID"] = corr_id
    return headers
