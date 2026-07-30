import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from src.core.database import Base
from src.infrastructure.models import ReviewModel, ReactionModel, ReviewReportModel, OutboxModel, AuditLogModel


@pytest.mark.asyncio
async def test_database_tables_created():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=True,
        poolclass=NullPool,
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
        result = await conn.execute(text("SELECT name FROM sqlite_master WHERE type='table';"))
        tables = [row[0] for row in result.fetchall()]
        print(f"Tables created: {tables}")
        
        expected_tables = ["reviews", "reactions", "review_reports", "outbox", "audit_log"]
        for table in expected_tables:
            assert table in tables, f"Table '{table}' not found! Tables: {tables}"

    await engine.dispose()