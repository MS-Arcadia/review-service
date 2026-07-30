import pytest
import pytest_asyncio
from typing import AsyncGenerator, Dict, Any, Generator
from unittest.mock import AsyncMock, MagicMock

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

from src.core.database import Base
from src.infrastructure.models import ReviewModel, ReactionModel, ReviewReportModel, OutboxModel, AuditLogModel
from src.application.ports import OwnershipCheckerPort, ReviewRepositoryPort
from src.infrastructure.repositories import PostgresReviewRepository
from src.infrastructure.ownership_checker import MockOwnershipChecker


@pytest.fixture(scope="function")
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        echo=True,
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )

    Base.metadata.create_all(engine)

    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()

    try:
        yield session
    finally:
        session.rollback()
        session.close()
        engine.dispose()


@pytest.fixture
def review_repo(db_session: Session) -> PostgresReviewRepository:
    return PostgresReviewRepository(db_session)


@pytest.fixture
def mock_ownership_checker() -> AsyncMock:
    mock = AsyncMock(spec=OwnershipCheckerPort)
    mock.user_owns_game = AsyncMock(return_value=True)
    return mock


@pytest.fixture
def mock_kafka_publisher() -> AsyncMock:
    mock = AsyncMock()
    mock.publish_event = AsyncMock(return_value=None)
    return mock


@pytest.fixture
def sample_review_data() -> Dict[str, Any]:
    return {
        "id": "review-123",
        "author_id": "user-456",
        "game_id": "game-789",
        "text": "This is a great game!",
        "sentiment": "LIKE",
        "status": "ACTIVE",
        "like_count": 0,
        "dislike_count": 0,
    }


@pytest.fixture
def current_user() -> Dict[str, Any]:
    return {
        "user_id": "user-456",
        "email": "test@example.com",
        "roles": ["BASIC_USER"],
    }


@pytest.fixture
def other_user() -> Dict[str, Any]:
    return {
        "user_id": "user-999",
        "email": "other@example.com",
        "roles": ["BASIC_USER"],
    }