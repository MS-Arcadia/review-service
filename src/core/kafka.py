import json
import asyncio
from typing import Optional, Dict, Any, Callable, List
from dataclasses import dataclass, field

from aiokafka import AIOKafkaProducer, AIOKafkaConsumer
from aiokafka.errors import KafkaError
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from src.core.config import settings
from src.core.logging import logger


@dataclass
class KafkaMessage:
    topic: str
    key: str
    value: Dict[str, Any]
    partition: Optional[int] = None
    offset: Optional[int] = None
    timestamp: Optional[int] = None


class KafkaProducerService:
    
    def __init__(self):
        self.producer: Optional[AIOKafkaProducer] = None
        self._started = False

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type(KafkaError),
    )
    async def start(self) -> None:
        self.producer = AIOKafkaProducer(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            enable_idempotence=True,  
            acks="all", 
            retries=5,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
            max_in_flight_requests_per_connection=1, 
        )
        await self.producer.start()
        self._started = True
        logger.info("Kafka producer started with idempotent configuration")

    async def stop(self) -> None:
        """Gracefully stop the Kafka producer"""
        if self.producer and self._started:
            await self.producer.stop()
            self._started = False
            logger.info("Kafka producer stopped")

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((KafkaError, Exception)),
    )
    async def publish(self, topic: str, key: str, value: Dict[str, Any]) -> None:
        
        if not self._started:
            await self.start()
        
        try:
            await self.producer.send_and_wait(topic, key=key, value=value)
            logger.debug(f"Published message to topic: {topic}, key: {key}")
        except KafkaError as e:
            logger.error(f"Failed to publish message to {topic}: {e}")
            raise


class KafkaConsumerService:
    
    def __init__(self):
        self.consumer: Optional[AIOKafkaConsumer] = None
        self.handlers: Dict[str, Callable[[KafkaMessage], Any]] = {}
        self._started = False
        self._running = False

    async def start(self) -> None:
        self.consumer = AIOKafkaConsumer(
            settings.TOPIC_USER_EVENTS,
            settings.TOPIC_GAME_EVENTS,
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            group_id=settings.KAFKA_CONSUMER_GROUP,
            auto_offset_reset=settings.KAFKA_AUTO_OFFSET_RESET,
            enable_auto_commit=True,
            auto_commit_interval_ms=5000,
            value_deserializer=lambda m: json.loads(m.decode("utf-8")),
            key_deserializer=lambda k: k.decode("utf-8") if k else None,
            max_poll_records=100,
            session_timeout_ms=30000,
            heartbeat_interval_ms=3000,
        )
        await self.consumer.start()
        self._started = True
        logger.info(f"Kafka consumer started for group: {settings.KAFKA_CONSUMER_GROUP}")

    async def stop(self) -> None:
        self._running = False
        if self.consumer and self._started:
            await self.consumer.stop()
            self._started = False
            logger.info("Kafka consumer stopped")

    def register_handler(self, event_type: str, handler: Callable[[KafkaMessage], Any]) -> None:
        
        self.handlers[event_type] = handler
        logger.info(f"Registered handler for event type: {event_type}")

    async def run(self) -> None:
        
        if not self._started:
            await self.start()

        self._running = True
        logger.info("Kafka consumer loop started")

        try:
            async for msg in self.consumer:
                if not self._running:
                    break

                try:
                    event = msg.value
                    event_type = event.get("event_type")
                    
                    if not event_type:
                        logger.warning("Received message without event_type")
                        continue

                    kafka_msg = KafkaMessage(
                        topic=msg.topic,
                        key=msg.key,
                        value=event,
                        partition=msg.partition,
                        offset=msg.offset,
                        timestamp=msg.timestamp,
                    )

                    handler = self.handlers.get(event_type)
                    
                    if handler:
                        await handler(kafka_msg)
                        logger.debug(f"Processed event: {event_type}, offset: {msg.offset}")
                    else:
                        logger.warning(f"No handler registered for event type: {event_type}")

                except Exception as e:
                    logger.error(f"Error processing message: {e}", exc_info=True)
                    continue

        except asyncio.CancelledError:
            logger.info("Kafka consumer loop cancelled")
        except Exception as e:
            logger.error(f"Fatal error in Kafka consumer loop: {e}", exc_info=True)
            raise
        finally:
            await self.stop()


class KafkaMultiTopicConsumer:
    
    def __init__(self, topics: List[str]):
        self.topics = topics
        self.consumer: Optional[AIOKafkaConsumer] = None
        self.handlers: Dict[str, Callable[[KafkaMessage], Any]] = {}
        self._started = False

    async def start(self) -> None:
        self.consumer = AIOKafkaConsumer(
            *self.topics,
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            group_id=f"{settings.KAFKA_CONSUMER_GROUP}-multi",
            auto_offset_reset=settings.KAFKA_AUTO_OFFSET_RESET,
            enable_auto_commit=True,
            value_deserializer=lambda m: json.loads(m.decode("utf-8")),
            key_deserializer=lambda k: k.decode("utf-8") if k else None,
        )
        await self.consumer.start()
        self._started = True
        logger.info(f"Multi-topic consumer started for topics: {self.topics}")

    async def stop(self) -> None:
        if self.consumer and self._started:
            await self.consumer.stop()
            self._started = False

    def register_handler(self, event_type: str, handler: Callable[[KafkaMessage], Any]) -> None:
        self.handlers[event_type] = handler

    async def run(self) -> None:
        if not self._started:
            await self.start()

        try:
            async for msg in self.consumer:
                event = msg.value
                event_type = event.get("event_type")
                
                handler = self.handlers.get(event_type)
                if handler:
                    kafka_msg = KafkaMessage(
                        topic=msg.topic,
                        key=msg.key,
                        value=event,
                        partition=msg.partition,
                        offset=msg.offset,
                        timestamp=msg.timestamp,
                    )
                    await handler(kafka_msg)

        except asyncio.CancelledError:
            await self.stop()
            raise