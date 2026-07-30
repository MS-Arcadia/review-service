import uuid
from typing import Optional
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from src.core.logging import correlation_id_var, logger


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    
    HEADER_NAME = "X-Correlation-ID"
    RESPONSE_HEADER = "X-Correlation-ID"
    
    async def dispatch(self, request: Request, call_next) -> Response:
        correlation_id = self._get_or_generate_correlation_id(request)
        
        token = correlation_id_var.set(correlation_id)
        
        request.state.correlation_id = correlation_id
        
        logger.debug(f"Processing request: {request.method} {request.url.path}")
        
        try:
            response = await call_next(request)
            
            response.headers[self.RESPONSE_HEADER] = correlation_id
            
            logger.debug(
                f"Request completed: {request.method} {request.url.path} "
                f"→ {response.status_code}"
            )
            
            return response
            
        except Exception as e:
            logger.error(
                f"Request failed: {request.method} {request.url.path} "
                f"→ {type(e).__name__}: {str(e)}",
                exc_info=True
            )
            raise
        finally:
            correlation_id_var.reset(token)
    
    def _get_or_generate_correlation_id(self, request: Request) -> str:
        correlation_id = request.headers.get(self.HEADER_NAME)
        
        if correlation_id:
            try:
                uuid.UUID(correlation_id)
                return correlation_id
            except ValueError:
                logger.warning(f"Invalid correlation ID format: {correlation_id}, generating new one")
        
        return str(uuid.uuid4())


def get_correlation_id() -> Optional[str]:
    return correlation_id_var.get()


def propagate_correlation_id(headers: dict) -> dict:
    corr_id = get_correlation_id()
    if corr_id:
        headers["X-Correlation-ID"] = corr_id
    return headers