from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class Sentiment(str, Enum):
    LIKE = "LIKE"
    DISLIKE = "DISLIKE"


class ReviewText(BaseModel):
    value: str = Field(..., min_length=1, max_length=1000)

    @field_validator("value")
    @classmethod
    def validate_text(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Review text cannot be empty")
        return stripped

    def __str__(self) -> str:
        return self.value


class ReviewStatus(str, Enum):
    ACTIVE = "ACTIVE"
    EDITED = "EDITED"
    DELETED = "DELETED"


class ReportStatus(str, Enum):
    OPEN = "OPEN"
    RESOLVED = "RESOLVED"
    REJECTED = "REJECTED"


class ReviewReport(BaseModel):
    id: str
    review_id: str
    reporter_id: str
    reason: str
    status: ReportStatus = ReportStatus.OPEN
    created_at: Optional[str] = None
    resolved_at: Optional[str] = None