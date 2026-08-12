from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True)

    APP_NAME: str = "Review Service"
    APP_ENV: str = "development"
    # Off by default, and opted into rather than out of. It drives SQLAlchemy's
    # echo and uvicorn's reload — both development conveniences — and defaulting
    # it on meant every deployment that did not think to set it printed every SQL
    # statement the outbox dispatcher issued into the platform's log stream.
    # Same reasoning as DATABASE_URL below: the unsafe value should not be what
    # you get by saying nothing.
    DEBUG: bool = False

    # HTTP
    HTTP_PORT: int = 8088

    # Database — required, no default. A default with embedded credentials is how a
    # service quietly talks to the wrong database in production.
    DATABASE_URL: str
    # Whether to create/verify tables at boot. False lets the process start (and
    # /livez report UP) with no reachable database at all — /readyz is what reports
    # DOWN in that case, rather than the whole process refusing to start.
    RUN_MIGRATIONS: bool = True

    # Kafka
    KAFKA_ENABLED: bool = True
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_CONSUMER_GROUP: str = "review-service"
    KAFKA_AUTO_OFFSET_RESET: str = "earliest"
    KAFKA_ENSURE_TOPICS: bool = True

    # Topics. review-service owns review-events (and its DLQ); it consumes
    # game-events and user-events, which it does not own and must not create.
    TOPIC_USER_EVENTS: str = "user-events"
    TOPIC_GAME_EVENTS: str = "game-events"
    TOPIC_REVIEW_EVENTS: str = "review-events"

    @property
    def owned_topics(self) -> list[str]:
        return [self.TOPIC_REVIEW_EVENTS, f"{self.TOPIC_REVIEW_EVENTS}.dlq"]

    # JWT — no default secret. A working default is how a development secret ends up
    # signing production tokens.
    JWT_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "arcadia-auth"
    JWT_AUDIENCE: str = "arcadia"

    # Service URLs
    CATALOG_SERVICE_URL: str = "http://catalog-service:8082"

    # Outbox
    OUTBOX_POLL_INTERVAL_SECONDS: int = 5
    OUTBOX_BATCH_SIZE: int = 100

    @model_validator(mode="after")
    def _check_secrets(self) -> "Settings":
        if not self.JWT_SECRET or len(self.JWT_SECRET) < 32:
            raise ValueError(
                "JWT_SECRET is required and must be at least 32 characters"
            )
        if not self.DATABASE_URL:
            raise ValueError("DATABASE_URL is required")
        return self


settings = Settings()
