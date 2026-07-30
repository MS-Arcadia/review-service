import json
import asyncio
from typing import Callable, Dict, Any, Optional
from aiokafka import AIOKafkaConsumer
from src.core.config import settings
from src.core.logging import logger


class KafkaConsumerService:

    def __init__(self):
        self.consumer: Optional[AIOKafkaConsumer] = None
        self.handlers: Dict[str, Callable] = {}

    async def start(self):
        self.consumer = AIOKafkaConsumer(
            settings.TOPIC_USER_EVENTS,
            settings.TOPIC_GAME_EVENTS,
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            group_id=settings.KAFKA_CONSUMER_GROUP,
            auto_offset_reset=settings.KAFKA_AUTO_OFFSET_RESET,
            enable_auto_commit=True,
            value_deserializer=lambda m: json.loads(m.decode('utf-8')),
        )
        await self.consumer.start()
        logger.info("Kafka consumer started")

    async def stop(self):
        if self.consumer:
            await self.consumer.stop()
            logger.info("Kafka consumer stopped")

    def register_handler(self, event_type: str, handler: Callable):
        self.handlers[event_type] = handler

    async def run(self):
        if not self.consumer:
            raise RuntimeError("Consumer not started")

        try:
            async for msg in self.consumer:
                try:
                    event = msg.value
                    event_type = event.get("event_type")
                    handler = self.handlers.get(event_type)

                    if handler:
                        await handler(event)
                    else:
                        logger.warning(f"No handler for event type: {event_type}")

                except Exception as e:
                    logger.error(f"Error processing message: {e}", exc_info=True)

        except asyncio.CancelledError:
            await self.stop()
            raise