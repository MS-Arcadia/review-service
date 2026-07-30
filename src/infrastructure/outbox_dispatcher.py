import asyncio
import json
from typing import Optional
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.core.config import settings
from src.core.logging import logger
from src.infrastructure.models import OutboxModel
from src.infrastructure.outbox import OutboxService
from src.infrastructure.kafka_producer import KafkaProducerService


class OutboxDispatcher:
    
    def __init__(
        self,
        session_factory: async_sessionmaker,
        producer: Optional[KafkaProducerService] = None,
        poll_interval: int = settings.OUTBOX_POLL_INTERVAL_SECONDS,
        batch_size: int = settings.OUTBOX_BATCH_SIZE,
    ):
        self.session_factory = session_factory
        self.producer = producer or KafkaProducerService()
        self.poll_interval = poll_interval
        self.batch_size = batch_size
        self._running = False
        self._task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        if self._running:
            return
        
        await self.producer.start()
        self._running = True
        self._task = asyncio.create_task(self._run())
        logger.info(f"Outbox dispatcher started (interval: {self.poll_interval}s, batch: {self.batch_size})")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self.producer.stop()
        logger.info("Outbox dispatcher stopped")

    async def _run(self) -> None:
        while self._running:
            try:
                await self._dispatch_batch()
            except Exception as e:
                logger.error(f"Error in outbox dispatcher: {e}", exc_info=True)
            
            await asyncio.sleep(self.poll_interval)

    async def _dispatch_batch(self) -> None:
        async with self.session_factory() as session:
            outbox_service = OutboxService(session)
            
            messages = await outbox_service.get_pending_messages(limit=self.batch_size)
            
            if not messages:
                return
            
            logger.info(f"Found {len(messages)} pending outbox messages")
            
            for msg in messages:
                try:
                    payload = json.loads(msg.payload)
                    
                    await self.producer.publish(
                        topic=msg.topic,
                        key=msg.key,
                        value=payload,
                    )
                    
                    await outbox_service.mark_as_sent(msg.id)
                    
                    logger.debug(f"Published outbox message: {msg.id} -> {msg.topic}")
                    
                except Exception as e:
                    logger.error(f"Failed to publish outbox message {msg.id}: {e}", exc_info=True)
                    continue


class OutboxDispatcherFactory:
    
    @staticmethod
    def create(
        session_factory: async_sessionmaker,
        producer: Optional[KafkaProducerService] = None,
    ) -> OutboxDispatcher:
        return OutboxDispatcher(
            session_factory=session_factory,
            producer=producer or KafkaProducerService(),
            poll_interval=settings.OUTBOX_POLL_INTERVAL_SECONDS,
            batch_size=settings.OUTBOX_BATCH_SIZE,
        )