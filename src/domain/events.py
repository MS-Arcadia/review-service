from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class DomainEvent:
    event_id: str
    event_type: str
    occurred_at: datetime
    aggregate_id: str
    aggregate_type: str


@dataclass
class ReviewPosted(DomainEvent):
    author_id: str
    game_id: str
    text: str
    sentiment: str

    def __init__(self, aggregate_id: str, author_id: str, game_id: str, text: str, sentiment: str):
        super().__init__(
            event_id=f"evt-{aggregate_id}-{datetime.utcnow().timestamp()}",
            event_type="ReviewPosted",
            occurred_at=datetime.utcnow(),
            aggregate_id=aggregate_id,
            aggregate_type="Review",
        )
        self.author_id = author_id
        self.game_id = game_id
        self.text = text
        self.sentiment = sentiment


@dataclass
class ReviewEdited(DomainEvent):
    author_id: str
    game_id: str
    old_text: str
    new_text: str

    def __init__(self, aggregate_id: str, author_id: str, game_id: str, old_text: str, new_text: str):
        super().__init__(
            event_id=f"evt-{aggregate_id}-{datetime.utcnow().timestamp()}",
            event_type="ReviewEdited",
            occurred_at=datetime.utcnow(),
            aggregate_id=aggregate_id,
            aggregate_type="Review",
        )
        self.author_id = author_id
        self.game_id = game_id
        self.old_text = old_text
        self.new_text = new_text


@dataclass
class ReviewDeleted(DomainEvent):
    author_id: str
    game_id: str

    def __init__(self, aggregate_id: str, author_id: str, game_id: str):
        super().__init__(
            event_id=f"evt-{aggregate_id}-{datetime.utcnow().timestamp()}",
            event_type="ReviewDeleted",
            occurred_at=datetime.utcnow(),
            aggregate_id=aggregate_id,
            aggregate_type="Review",
        )
        self.author_id = author_id
        self.game_id = game_id


@dataclass
class ReviewReported(DomainEvent):
    reporter_id: str
    review_id: str
    reason: str

    def __init__(self, aggregate_id: str, reporter_id: str, review_id: str, reason: str):
        super().__init__(
            event_id=f"evt-{aggregate_id}-{datetime.utcnow().timestamp()}",
            event_type="ReviewReported",
            occurred_at=datetime.utcnow(),
            aggregate_id=aggregate_id,
            aggregate_type="Report",
        )
        self.reporter_id = reporter_id
        self.review_id = review_id
        self.reason = reason


@dataclass
class ReviewReacted(DomainEvent):
    review_id: str
    user_id: str
    reaction_type: str  # LIKE | DISLIKE

    def __init__(self, aggregate_id: str, review_id: str, user_id: str, reaction_type: str):
        super().__init__(
            event_id=f"evt-{aggregate_id}-{datetime.utcnow().timestamp()}",
            event_type="ReviewReacted",
            occurred_at=datetime.utcnow(),
            aggregate_id=aggregate_id,
            aggregate_type="Review",
        )
        self.review_id = review_id
        self.user_id = user_id
        self.reaction_type = reaction_type