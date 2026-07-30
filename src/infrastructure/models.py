from sqlalchemy import Column, String, Integer, DateTime, Text, Index, JSON
from sqlalchemy.sql import func

from src.core.database import Base


class ReviewModel(Base):
    __tablename__ = "reviews"

    id = Column(String(36), primary_key=True)
    author_id = Column(String(36), nullable=False, index=True)
    game_id = Column(String(36), nullable=False, index=True)
    text = Column(Text, nullable=False)
    sentiment = Column(String(10), nullable=False)
    status = Column(String(10), nullable=False, default="ACTIVE")
    like_count = Column(Integer, nullable=False, default=0)
    dislike_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    edited_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index("idx_reviews_game_status", "game_id", "status"),
        Index("idx_reviews_author_status", "author_id", "status"),
    )


class ReactionModel(Base):
    __tablename__ = "reactions"

    id = Column(String(36), primary_key=True)
    review_id = Column(String(36), nullable=False, index=True)
    user_id = Column(String(36), nullable=False, index=True)
    reaction_type = Column(String(10), nullable=False)
    created_at = Column(DateTime, nullable=False, server_default=func.now())

    __table_args__ = (
        Index("idx_reactions_review_user", "review_id", "user_id", unique=True),
    )


class ReviewReportModel(Base):
    __tablename__ = "review_reports"

    id = Column(String(36), primary_key=True)
    review_id = Column(String(36), nullable=False, index=True)
    reporter_id = Column(String(36), nullable=False, index=True)
    reason = Column(String(500), nullable=False)
    status = Column(String(20), nullable=False, default="OPEN")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    resolved_at = Column(DateTime, nullable=True)


class OutboxModel(Base):
    __tablename__ = "outbox"

    id = Column(String(36), primary_key=True)
    topic = Column(String(100), nullable=False)
    key = Column(String(100), nullable=False)
    payload = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    sent_at = Column(DateTime, nullable=True)
    status = Column(String(20), nullable=False, default="PENDING")

    __table_args__ = (
        Index("idx_outbox_status_created", "status", "created_at"),
    )


class AuditLogModel(Base):
    __tablename__ = "audit_log"

    id = Column(String(36), primary_key=True)
    event_type = Column(String(50), nullable=False)
    aggregate_id = Column(String(36), nullable=False)
    actor_id = Column(String(36), nullable=False)
    payload = Column(JSON, nullable=False)
    created_at = Column(DateTime, nullable=False, server_default=func.now())