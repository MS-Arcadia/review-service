import asyncio
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from src.core.config import settings
from src.core.database import engine, Base, AsyncSessionLocal, check_database
from src.core.errors import install_error_handlers
from src.core.logging import logger, setup_logging
from src.interfaces.api.routes import router
from src.interfaces.middleware.correlation import CorrelationIdMiddleware
from src.infrastructure.kafka_consumer import KafkaConsumerService
from src.infrastructure.kafka_producer import ensure_topics
from src.infrastructure.outbox_dispatcher import OutboxDispatcher

requests_total = Counter(
    "arcadia_http_requests_total",
    "HTTP requests handled.",
    ["service", "method", "route", "status"],
)
request_duration = Histogram(
    "arcadia_http_request_duration_seconds",
    "How long HTTP requests took.",
    ["service", "method", "route"],
)


async def _handle_game_event(event: dict) -> None:
    """game-events is a shared topic; unrecognised event types are ignored rather
    than dead-lettered. Today review-service only logs these for observability —
    ownership itself is checked synchronously against catalog-service."""
    logger.debug(f"Received game event: {event.get('event_type')}")


async def _handle_user_event(event: dict) -> None:
    """Same convention for user-events: log and no-op for event types this service
    does not yet act on."""
    logger.debug(f"Received user event: {event.get('event_type')}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.RUN_MIGRATIONS:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    outbox_dispatcher = None
    kafka_consumer = None

    if settings.KAFKA_ENABLED:
        if settings.KAFKA_ENSURE_TOPICS:
            await ensure_topics(settings.owned_topics)

        outbox_dispatcher = OutboxDispatcher(session_factory=AsyncSessionLocal)
        await outbox_dispatcher.start()

        kafka_consumer = KafkaConsumerService()
        # game-events / user-events are shared topics: an event type nobody
        # registered a handler for is logged and ignored, never dead-lettered.
        kafka_consumer.register_handler(
            "arcadia.catalog.v1.GamePublished", _handle_game_event
        )
        kafka_consumer.register_handler(
            "arcadia.catalog.v1.GameWithdrawn", _handle_game_event
        )
        kafka_consumer.register_handler(
            "arcadia.auth.v1.UserBanned", _handle_user_event
        )
        kafka_consumer.register_handler(
            "arcadia.auth.v1.UserUnbanned", _handle_user_event
        )
        await kafka_consumer.start()

        app.state.kafka_consumer = kafka_consumer
        app.state.consumer_task = asyncio.create_task(kafka_consumer.run())

    app.state.outbox_dispatcher = outbox_dispatcher

    logger.info("Review Service started successfully")

    yield

    if kafka_consumer is not None:
        consumer_task = app.state.consumer_task
        if consumer_task is not None:
            consumer_task.cancel()
        await kafka_consumer.stop()
    if outbox_dispatcher is not None:
        await outbox_dispatcher.stop()
    await engine.dispose()
    logger.info("Review Service stopped")


# Before anything constructs a logger. setup_logging was written and never
# called, so this service ran on Python's default configuration: plain-text
# lines instead of JSON, no correlation id on any of them, and SQLAlchemy's
# engine logger left at INFO — which put every SQL statement the outbox
# dispatcher issued into the platform's log stream, three lines per poll.
setup_logging(settings.APP_ENV)

app = FastAPI(
    title=settings.APP_NAME,
    description="Review Service for Arcadia Platform",
    version="1.0.0",
    lifespan=lifespan,
)

install_error_handlers(app)
app.include_router(router)


@app.middleware("http")
async def _observe(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - started

    route = request.scope.get("route")
    route_label = getattr(route, "path", request.url.path)
    requests_total.labels(
        "review-service", request.method, route_label, str(response.status_code)
    ).inc()
    request_duration.labels("review-service", request.method, route_label).observe(
        elapsed
    )
    return response


# Added last, deliberately: Starlette's add_middleware() prepends, so whichever
# middleware is registered last ends up outermost — directly under ServerErrorMiddleware,
# with nothing else between them. This used to be added before `_observe`, which put
# metrics outer and correlation inner. BaseHTTPMiddleware runs everything inside it in a
# separate anyio task and, on an exception, re-raises it back in the *parent* task rather
# than the one where it originated — so the id this middleware sets was invisible by the
# time install_error_handlers's catch-all `Exception` handler (which Starlette pulls out
# into ServerErrorMiddleware regardless of where it is registered) tried to log with it.
# Being outermost removes that hop.
app.add_middleware(CorrelationIdMiddleware)


@app.get("/livez", include_in_schema=False)
async def livez():
    return {"status": "UP"}


@app.get("/readyz", include_in_schema=False)
async def readyz():
    try:
        await check_database()
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={
                "status": "DOWN",
                "service": "review-service",
                "checks": {"postgres": {"status": "DOWN", "error": str(e)[:200]}},
            },
        )
    return {
        "status": "UP",
        "service": "review-service",
        "checks": {"postgres": {"status": "UP"}},
    }


@app.get("/metrics", include_in_schema=False)
async def metrics():
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "src.main:app",
        host="0.0.0.0",
        port=settings.HTTP_PORT,
        reload=settings.DEBUG,
    )
