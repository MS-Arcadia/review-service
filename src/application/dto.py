from typing import Optional, List
from pydantic import BaseModel, Field, field_validator
from src.domain.value_objects import MAX_REVIEW_WORDS, Sentiment


def _validate_word_count(v: str) -> str:
    stripped = v.strip()
    if not stripped:
        raise ValueError("Review text cannot be empty")
    if len(stripped.split()) > MAX_REVIEW_WORDS:
        raise ValueError(f"Review text cannot exceed {MAX_REVIEW_WORDS} words")
    return stripped


class CreateReviewRequest(BaseModel):
    game_id: str
    text: str = Field(..., min_length=1)
    sentiment: Sentiment

    @field_validator("text")
    @classmethod
    def validate_text(cls, v: str) -> str:
        return _validate_word_count(v)


class EditReviewRequest(BaseModel):
    text: str = Field(..., min_length=1)
    sentiment: Optional[Sentiment] = None

    @field_validator("text")
    @classmethod
    def validate_text(cls, v: str) -> str:
        return _validate_word_count(v)


class ReviewResponse(BaseModel):
    id: str
    author_id: str
    game_id: str
    text: str
    sentiment: str
    status: str
    like_count: int
    dislike_count: int
    created_at: str
    edited_at: Optional[str] = None


class ReviewListResponse(BaseModel):
    reviews: List[ReviewResponse]
    total: int
    page: int
    page_size: int


class AverageRatingResponse(BaseModel):
    game_id: str
    average_rating: Optional[float]
    total_reviews: int
    likes: int
    dislikes: int


class ReportReviewRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class ReactReviewRequest(BaseModel):
    reaction_type: str  # LIKE | DISLIKE


class ReportResponse(BaseModel):
    id: str
    review_id: str
    reporter_id: str
    reason: str
    status: str
    created_at: Optional[str] = None
    resolved_at: Optional[str] = None


class ReportListResponse(BaseModel):
    reports: List[ReportResponse]
    total: int
    page: int
    page_size: int
