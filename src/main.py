from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import asyncio

from src.core.config import settings
from src.core.database import engine, Base
from src.core.logging import logger
from src.interfaces.api.routes import router
from src.interfaces.middleware.correlation import CorrelationIdMiddleware
from src.infrastructure.kafka_consumer import KafkaConsumerService
from src.infrastructure.outbox_dispatcher import OutboxDispatcher


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    outbox_dispatcher = OutboxDispatcher()
    outbox_task = asyncio.create_task(outbox_dispatcher.run())
    
    kafka_consumer = KafkaConsumerService()
    await kafka_consumer.start()
    consumer_task = asyncio.create_task(kafka_consumer.run())
    
    app.state.outbox_dispatcher = outbox_dispatcher
    app.state.kafka_consumer = kafka_consumer
    app.state.outbox_task = outbox_task
    app.state.consumer_task = consumer_task
    
    logger.info("Review Service started successfully")
    
    yield
    
    outbox_task.cancel()
    consumer_task.cancel()
    await kafka_consumer.stop()
    await engine.dispose()
    logger.info("Review Service stopped")


app = FastAPI(
    title=settings.APP_NAME,
    description="Review Service for Arcadia Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(CorrelationIdMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

@app.get("/health")
async def health():
    return {"status": "healthy", "service": "review-service"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
    )