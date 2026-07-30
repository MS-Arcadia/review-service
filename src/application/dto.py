from typing import Optional, List
from pydantic import BaseModel, Field, field_validator
from src.domain.value_objects import Sentiment


class CreateReviewRequest(BaseModel):
    game_id: str
    text: str = Field(..., min_length=1, max_length=1000)
    sentiment: Sentiment

    @field_validator("text")
    @classmethod
    def validate_text(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Review text cannot be empty")
        return stripped


class EditReviewRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000)
    sentiment: Optional[Sentiment] = None

    @field_validator("text")
    @classmethod
    def validate_text(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Review text cannot be empty")
        return stripped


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