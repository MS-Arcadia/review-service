from typing import Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "Review Service"
    APP_ENV: str = "development"
    DEBUG: bool = True

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://review_user:review_pass@localhost:5432/review_db"

    # Kafka
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_CONSUMER_GROUP: str = "review-service"
    KAFKA_AUTO_OFFSET_RESET: str = "earliest"

    # Topics
    TOPIC_USER_EVENTS: str = "user-events"
    TOPIC_GAME_EVENTS: str = "game-events"
    TOPIC_REVIEW_EVENTS: str = "review-events"

    # JWT
    JWT_SECRET_KEY: str = "your-secret-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"

    # Service URLs
    PROFILE_SERVICE_URL: str = "http://profile-service:8000"

    # Outbox
    OUTBOX_POLL_INTERVAL_SECONDS: int = 5
    OUTBOX_BATCH_SIZE: int = 100

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()