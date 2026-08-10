import json
import uuid
from datetime import datetime, timezone
from typing import Dict, List
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.models import OutboxModel


class OutboxService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add_outbox_message(self, topic: str, key: str, payload: Dict) -> None:
        outbox = OutboxModel(
            id=str(uuid.uuid4()),
            topic=topic,
            key=key,
            payload=json.dumps(payload),
            status="PENDING",
        )
        self.session.add(outbox)

    async def get_pending_messages(self, limit: int = 100) -> List[OutboxModel]:
        stmt = (
            select(OutboxModel)
            .where(OutboxModel.status == "PENDING")
            .order_by(OutboxModel.created_at)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def mark_as_sent(self, outbox_id: str) -> None:
        stmt = (
            update(OutboxModel)
            .where(OutboxModel.id == outbox_id)
            .values(
                status="SENT", sent_at=datetime.now(timezone.utc).replace(tzinfo=None)
            )
        )
        await self.session.execute(stmt)
        await self.session.commit()
