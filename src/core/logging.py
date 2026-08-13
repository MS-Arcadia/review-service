import logging
import sys
import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from contextvars import ContextVar
from logging import LogRecord, Filter, Formatter

correlation_id_var: ContextVar[Optional[str]] = ContextVar(
    "correlation_id", default=None
)


class CorrelationIdFilter(Filter):
    def filter(self, record: LogRecord) -> bool:
        record.correlation_id = correlation_id_var.get() or "unknown"
        return True


class JsonFormatter(Formatter):
    def __init__(self):
        super().__init__()
        self.default_fields = {
            "service": "review-service",
            "environment": "production",
        }

    def format(self, record: LogRecord) -> str:
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
            "correlation_id": getattr(record, "correlation_id", "unknown"),
            **self.default_fields,
        }

        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        if hasattr(record, "extra"):
            log_entry.update(record.extra)

        return json.dumps(log_entry)


class ConsoleFormatter(Formatter):
    COLORS = {
        "DEBUG": "\033[36m",  # Cyan
        "INFO": "\033[32m",  # Green
        "WARNING": "\033[33m",  # Yellow
        "ERROR": "\033[31m",  # Red
        "CRITICAL": "\033[41m",  # Red background
    }
    RESET = "\033[0m"

    def format(self, record: LogRecord) -> str:
        color = self.COLORS.get(record.levelname, self.RESET)
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        corr_id = getattr(record, "correlation_id", "unknown")[:8]

        return (
            f"{color}[{timestamp}] [{corr_id}] "
            f"{record.levelname:8} {record.name:15} "
            f"{record.getMessage()}{self.RESET}"
        )


class ContextLogger:
    def __init__(self, name: str = "arcadia.review"):
        self.logger = logging.getLogger(name)
        self._extra: Dict[str, Any] = {}

    def with_context(self, **kwargs) -> "ContextLogger":
        new_logger = ContextLogger(self.logger.name)
        new_logger._extra = {**self._extra, **kwargs}
        return new_logger

    def _log(self, level: int, message: str, *args, **kwargs) -> None:
        extra = kwargs.pop("extra", {})
        extra.update(self._extra)

        corr_id = correlation_id_var.get()
        if corr_id:
            extra["correlation_id"] = corr_id

        kwargs["extra"] = extra
        self.logger.log(level, message, *args, **kwargs)

    def debug(self, msg: str, *args, **kwargs) -> None:
        self._log(logging.DEBUG, msg, *args, **kwargs)

    def info(self, msg: str, *args, **kwargs) -> None:
        self._log(logging.INFO, msg, *args, **kwargs)

    def warning(self, msg: str, *args, **kwargs) -> None:
        self._log(logging.WARNING, msg, *args, **kwargs)

    def error(self, msg: str, *args, **kwargs) -> None:
        self._log(logging.ERROR, msg, *args, **kwargs)

    def critical(self, msg: str, *args, **kwargs) -> None:
        self._log(logging.CRITICAL, msg, *args, **kwargs)

    def exception(self, msg: str, *args, **kwargs) -> None:
        self._log(logging.ERROR, msg, *args, exc_info=True, **kwargs)


def setup_logging(env: str = "development") -> None:
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG if env == "development" else logging.INFO)

    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(CorrelationIdFilter())

    if env == "development":
        handler.setFormatter(ConsoleFormatter())
    else:
        handler.setFormatter(JsonFormatter())

    root_logger.addHandler(handler)

    logging.getLogger("aiokafka").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    # uvicorn installs its own handlers and does not propagate, so everything
    # above missed it and its lines went out as plain text beside this service's
    # JSON. Clearing the handlers routes uvicorn's startup and error output
    # through the same formatter.
    #
    # uvicorn.access is silenced outright rather than reformatted: it is written
    # by the protocol layer after the ASGI app has returned, which is outside the
    # scope of the correlation id, so it can never carry one. The access line
    # comes from CorrelationIdMiddleware, where the id is in scope.
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True

    access_logger = logging.getLogger("uvicorn.access")
    access_logger.handlers = []
    access_logger.propagate = False


logger = ContextLogger("arcadia.review")


class LoggerMixin:
    @property
    def logger(self) -> ContextLogger:
        return ContextLogger(f"arcadia.review.{self.__class__.__name__}")
