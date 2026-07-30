from typing import Optional, List
from pydantic import BaseModel, Field, field_validator, ConfigDict

from src.domain.value_objects import MAX_REVIEW_WORDS, Sentiment


# ============= Request Schemas =============


class CreateReviewRequest(BaseModel):
    game_id: str = Field(..., description="ID of the game being reviewed")
    text: str = Field(
        ..., min_length=1, description=f"Review content (1-{MAX_REVIEW_WORDS} words)"
    )
    sentiment: Sentiment = Field(..., description="LIKE or DISLIKE")

    @field_validator("text")
    @classmethod
    def validate_text(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Review text cannot be empty or whitespace only")
        if len(stripped.split()) > MAX_REVIEW_WORDS:
            raise ValueError(f"Review text cannot exceed {MAX_REVIEW_WORDS} words")
        return stripped


class EditReviewRequest(BaseModel):
    text: Optional[str] = Field(
        None, min_length=1, description="Updated review content"
    )
    sentiment: Optional[Sentiment] = Field(
        None, description="Updated sentiment (LIKE or DISLIKE)"
    )

    @field_validator("text")
    @classmethod
    def validate_text(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            stripped = v.strip()
            if not stripped:
                raise ValueError("Review text cannot be empty or whitespace only")
            if len(stripped.split()) > MAX_REVIEW_WORDS:
                raise ValueError(f"Review text cannot exceed {MAX_REVIEW_WORDS} words")
            return stripped
        return v


class ReportReviewRequest(BaseModel):
    reason: str = Field(
        ..., min_length=3, max_length=500, description="Reason for reporting the review"
    )


class ReactReviewRequest(BaseModel):
    reaction_type: str = Field(
        ..., pattern="^(LIKE|DISLIKE)$", description="LIKE or DISLIKE"
    )


class ListReviewsQuery(BaseModel):
    limit: int = Field(20, ge=1, le=100, description="Number of reviews per page")
    offset: int = Field(0, ge=0, description="Number of reviews to skip")
    sort_by: str = Field(
        "created_at",
        pattern="^(created_at|like_count|dislike_count)$",
        description="Field to sort by",
    )
    sort_order: str = Field(
        "desc", pattern="^(asc|desc)$", description="Sort direction"
    )


# ============= Response Schemas =============


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str = Field(..., description="Unique review identifier")
    author_id: str = Field(..., description="ID of the review author")
    game_id: str = Field(..., description="ID of the reviewed game")
    text: str = Field(..., description="Review content")
    sentiment: str = Field(..., description="LIKE or DISLIKE")
    status: str = Field(..., description="ACTIVE, EDITED, or DELETED")
    like_count: int = Field(..., description="Number of likes")
    dislike_count: int = Field(..., description="Number of dislikes")
    created_at: str = Field(..., description="ISO timestamp of creation")
    edited_at: Optional[str] = Field(None, description="ISO timestamp of last edit")


class ReviewListResponse(BaseModel):
    reviews: List[ReviewResponse] = Field(..., description="List of reviews")
    total: int = Field(..., description="Total number of reviews for this query")
    page: int = Field(..., description="Current page number (1-indexed)")
    page_size: int = Field(..., description="Number of reviews per page")

    @property
    def total_pages(self) -> int:
        return (
            (self.total + self.page_size - 1) // self.page_size if self.total > 0 else 0
        )


class AverageRatingResponse(BaseModel):
    game_id: str = Field(..., description="ID of the game")
    average_rating: Optional[float] = Field(
        None, description="Average rating (LIKE=1, DISLIKE=0), null if no reviews"
    )
    total_reviews: int = Field(..., description="Total number of reviews")
    likes: int = Field(..., description="Total number of likes")
    dislikes: int = Field(..., description="Total number of dislikes")


class ReportResponse(BaseModel):
    id: str = Field(..., description="Report identifier")
    review_id: str = Field(..., description="ID of the reported review")
    reporter_id: str = Field(..., description="ID of the reporter")
    reason: str = Field(..., description="Report reason")
    status: str = Field(..., description="OPEN, RESOLVED, or REJECTED")
    created_at: str = Field(..., description="ISO timestamp of creation")
    resolved_at: Optional[str] = Field(None, description="ISO timestamp of resolution")


class ReactionResponse(BaseModel):
    review_id: str = Field(..., description="ID of the review")
    user_id: str = Field(..., description="ID of the user")
    reaction_type: str = Field(..., description="LIKE or DISLIKE")
    created_at: str = Field(..., description="ISO timestamp of creation")


# ============= Event Schemas (for Kafka) =============


class ReviewEventData(BaseModel):
    event_id: str = Field(..., description="Unique event identifier")
    event_type: str = Field(
        ..., description="Type of event (ReviewPosted, ReviewEdited, etc.)"
    )
    aggregate_id: str = Field(..., description="ID of the review aggregate")
    aggregate_type: str = Field("Review", description="Type of the aggregate")
    occurred_at: str = Field(..., description="ISO timestamp of event occurrence")
    data: dict = Field(..., description="Event payload data")


class ReviewPostedEventData(ReviewEventData):
    data: dict = Field(..., description="Contains author_id, game_id, text, sentiment")


class ReviewEditedEventData(ReviewEventData):
    data: dict = Field(
        ..., description="Contains author_id, game_id, old_text, new_text"
    )


class ReviewDeletedEventData(ReviewEventData):
    data: dict = Field(..., description="Contains author_id, game_id")


class ReviewReportedEventData(ReviewEventData):
    data: dict = Field(..., description="Contains reporter_id, review_id, reason")


class ReviewReactedEventData(ReviewEventData):
    data: dict = Field(..., description="Contains review_id, user_id, reaction_type")


# ============= Health Check =============


class HealthResponse(BaseModel):
    status: str = Field(..., description="Service status (healthy/unhealthy)")
    service: str = Field("review-service", description="Service name")
    version: str = Field("1.0.0", description="Service version")
    timestamp: str = Field(..., description="ISO timestamp of health check")
