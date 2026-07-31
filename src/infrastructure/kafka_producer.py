import contextlib
import json
from typing import Optional, Dict, Any, List
from aiokafka import AIOKafkaProducer
from aiokafka.admin import AIOKafkaAdminClient, NewTopic
from aiokafka.errors import KafkaError, TopicAlreadyExistsError
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from src.core.config import settings
from src.core.logging import logger


async def ensure_topics(
    topics: List[str], *, partitions: int = 1, replication: int = 1
) -> None:
    """Create the topics this service owns (review-events and its DLQ).

    Broker-side auto-creation is off across the platform, so a typo in a topic name
    would otherwise silently create a topic nobody ever produces to or consumes from.
    """
    admin = AIOKafkaAdminClient(bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS)
    await admin.start()
    try:
        wanted = [
            NewTopic(name=t, num_partitions=partitions, replication_factor=replication)
            for t in topics
        ]
        with contextlib.suppress(TopicAlreadyExistsError):
            await admin.create_topics(wanted)
        logger.info(f"Ensured topics exist: {topics}")
    finally:
        await admin.close()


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
            # This aiokafka version's AIOKafkaProducer.__init__ has neither
            # `retries` nor `max_in_flight_requests_per_connection` —
            # `enable_idempotence=True` is what bounds in-flight requests and
            # makes retrying safe on this client, with no count to configure.
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
        )
        await self.producer.start()
        self._started = True
        logger.info("Kafka producer started with idempotent configuration")

    async def stop(self) -> None:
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
            future = await self.producer.send(topic, key=key, value=value)
            result = await future
            logger.debug(
                f"Published message to topic: {topic}, key: {key}, partition: {result.partition}, offset: {result.offset}"
            )
        except KafkaError as e:
            logger.error(f"Failed to publish message to {topic}: {e}")
            raise


class KafkaOutboxPublisher:
    def __init__(self, outbox_service):
        self.outbox_service = outbox_service

    async def publish_event(self, topic: str, key: str, event: Dict[str, Any]) -> None:
        await self.outbox_service.add_outbox_message(
            topic=topic,
            key=key,
            payload=event,
        )
        logger.debug(f"Stored event in outbox: {event.get('event_type')} -> {topic}")


class DirectKafkaPublisher:
    def __init__(self, producer: KafkaProducerService):
        self.producer = producer

    async def publish_event(self, topic: str, key: str, event: Dict[str, Any]) -> None:
        await self.producer.publish(topic, key, event)
        logger.debug(f"Directly published event: {event.get('event_type')} -> {topic}")
