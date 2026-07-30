import os

# Settings() validates required env vars at import time (fail-fast in production);
# tests need something to fail fast *with*. These are test-only values, set before
# `src.core.config` (or anything importing it) is ever imported.
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://unused:unused@localhost:5432/unused"
)
os.environ.setdefault("JWT_SECRET", "test-only-secret-at-least-32-characters-long")

import pytest
import pytest_asyncio
from typing import AsyncGenerator, Dict, Any
from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from src.core.database import Base
from src.application.ports import OwnershipCheckerPort
from src.infrastructure.repositories import PostgresReviewRepository


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    # aiosqlite in-memory, exercising the same async session/engine code path as
    # production Postgres — a synchronous SQLite session here would hide the
    # "missing await" class of bug the async repository is supposed to catch.
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    SessionLocal = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    session = SessionLocal()

    try:
        yield session
    finally:
        await session.rollback()
        await session.close()
        await engine.dispose()


@pytest.fixture
def review_repo(db_session: AsyncSession) -> PostgresReviewRepository:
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
