import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

PRODUCER = "review-service"
SCHEMA_VERSION = 1


def _new_event_id() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class DomainEvent:
    event_id: str
    event_type: str
    schema_version: int
    occurred_at: datetime
    producer: str
    aggregate_id: str
    aggregate_type: str


@dataclass
class ReviewPosted(DomainEvent):
    author_id: str
    game_id: str
    text: str
    sentiment: str

    def __init__(
        self, aggregate_id: str, author_id: str, game_id: str, text: str, sentiment: str
    ):
        super().__init__(
            event_id=_new_event_id(),
            event_type="arcadia.review.v1.ReviewPosted",
            schema_version=SCHEMA_VERSION,
            occurred_at=_now(),
            producer=PRODUCER,
            aggregate_id=aggregate_id,
            aggregate_type="review",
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

    def __init__(
        self,
        aggregate_id: str,
        author_id: str,
        game_id: str,
        old_text: str,
        new_text: str,
    ):
        super().__init__(
            event_id=_new_event_id(),
            event_type="arcadia.review.v1.ReviewEdited",
            schema_version=SCHEMA_VERSION,
            occurred_at=_now(),
            producer=PRODUCER,
            aggregate_id=aggregate_id,
            aggregate_type="review",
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
            event_id=_new_event_id(),
            event_type="arcadia.review.v1.ReviewDeleted",
            schema_version=SCHEMA_VERSION,
            occurred_at=_now(),
            producer=PRODUCER,
            aggregate_id=aggregate_id,
            aggregate_type="review",
        )
        self.author_id = author_id
        self.game_id = game_id


@dataclass
class ReviewReported(DomainEvent):
    reporter_id: str
    review_id: str
    reason: str

    def __init__(
        self, aggregate_id: str, reporter_id: str, review_id: str, reason: str
    ):
        super().__init__(
            event_id=_new_event_id(),
            event_type="arcadia.review.v1.ReviewReported",
            schema_version=SCHEMA_VERSION,
            occurred_at=_now(),
            producer=PRODUCER,
            aggregate_id=aggregate_id,
            aggregate_type="report",
        )
        self.reporter_id = reporter_id
        self.review_id = review_id
        self.reason = reason


@dataclass
class ReviewReacted(DomainEvent):
    review_id: str
    user_id: str
    reaction_type: str  # LIKE | DISLIKE

    def __init__(
        self, aggregate_id: str, review_id: str, user_id: str, reaction_type: str
    ):
        super().__init__(
            event_id=_new_event_id(),
            event_type="arcadia.review.v1.ReviewReacted",
            schema_version=SCHEMA_VERSION,
            occurred_at=_now(),
            producer=PRODUCER,
            aggregate_id=aggregate_id,
            aggregate_type="review",
        )
        self.review_id = review_id
        self.user_id = user_id
        self.reaction_type = reaction_type


@dataclass
class ReviewReportResolved(DomainEvent):
    review_id: str
    report_id: str
    resolved_by: str
    review_deleted: bool
    reporter_id: str

    def __init__(
        self,
        aggregate_id: str,
        review_id: str,
        report_id: str,
        resolved_by: str,
        review_deleted: bool,
        reporter_id: str,
    ):
        super().__init__(
            event_id=_new_event_id(),
            event_type="arcadia.review.v1.ReviewReportResolved",
            schema_version=SCHEMA_VERSION,
            occurred_at=_now(),
            producer=PRODUCER,
            aggregate_id=aggregate_id,
            aggregate_type="report",
        )
        self.review_id = review_id
        self.report_id = report_id
        self.resolved_by = resolved_by
        self.review_deleted = review_deleted
        self.reporter_id = reporter_id
