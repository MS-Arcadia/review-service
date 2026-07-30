import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any
from src.domain.entities import Review
from src.domain.value_objects import ReviewText, Sentiment, ReviewStatus
from src.domain.events import (
    ReviewPosted, ReviewEdited, ReviewDeleted, ReviewReported, ReviewReacted
)
from src.application.ports import ReviewRepositoryPort, EventPublisherPort, OwnershipCheckerPort
from src.application.dto import CreateReviewRequest, EditReviewRequest


class PostReviewUseCase:
    
    def __init__(
        self,
        review_repo: ReviewRepositoryPort,
        event_publisher: EventPublisherPort,
        ownership_checker: OwnershipCheckerPort,
    ):
        self.review_repo = review_repo
        self.event_publisher = event_publisher
        self.ownership_checker = ownership_checker

    async def execute(self, request: CreateReviewRequest, user_id: str) -> Review:
        if not await self.ownership_checker.user_owns_game(user_id, request.game_id):
            raise ValueError("User does not own this game")

        review_id = str(uuid.uuid4())
        text_vo = ReviewText(value=request.text)
        
        review = Review(
            id=review_id,
            author_id=user_id,
            game_id=request.game_id,
            text=text_vo,
            sentiment=request.sentiment,
        )

        saved_review = self.review_repo.save(review)

        event = ReviewPosted(
            aggregate_id=review_id,
            author_id=user_id,
            game_id=request.game_id,
            text=request.text,
            sentiment=request.sentiment.value,
        )

        await self.event_publisher.publish_event(
            topic="review-events",
            key=review_id,
            event={
                "event_id": event.event_id,
                "event_type": event.event_type,
                "aggregate_id": event.aggregate_id,
                "aggregate_type": event.aggregate_type,
                "occurred_at": event.occurred_at.isoformat(),
                "data": {
                    "author_id": event.author_id,
                    "game_id": event.game_id,
                    "text": event.text,
                    "sentiment": event.sentiment,
                }
            }
        )

        return saved_review


class EditReviewUseCase:
    
    def __init__(
        self,
        review_repo: ReviewRepositoryPort,
        event_publisher: EventPublisherPort,
    ):
        self.review_repo = review_repo
        self.event_publisher = event_publisher

    async def execute(self, review_id: str, request: EditReviewRequest, user_id: str) -> Review:
        review = self.review_repo.find_by_id(review_id)
        
        if not review:
            raise ValueError("Review not found")
        
        if review.author_id != user_id:
            raise PermissionError("You can only edit your own reviews")

        old_text = review.text
        review.edit(request.text)

        if request.sentiment and request.sentiment != review.sentiment:
            review.sentiment = request.sentiment

        saved_review = self.review_repo.save(review)

        event = ReviewEdited(
            aggregate_id=review_id,
            author_id=user_id,
            game_id=review.game_id,
            old_text=old_text,
            new_text=review.text,
        )

        await self.event_publisher.publish_event(
            topic="review-events",
            key=review_id,
            event={
                "event_id": event.event_id,
                "event_type": event.event_type,
                "aggregate_id": event.aggregate_id,
                "aggregate_type": event.aggregate_type,
                "occurred_at": event.occurred_at.isoformat(),
                "data": {
                    "author_id": event.author_id,
                    "game_id": event.game_id,
                    "old_text": event.old_text,
                    "new_text": event.new_text,
                }
            }
        )

        return saved_review


class DeleteReviewUseCase:
    
    def __init__(
        self,
        review_repo: ReviewRepositoryPort,
        event_publisher: EventPublisherPort,
    ):
        self.review_repo = review_repo
        self.event_publisher = event_publisher

    async def execute(self, review_id: str, user_id: str) -> None:
        review = self.review_repo.find_by_id(review_id)
        
        if not review:
            raise ValueError("Review not found")
        
        if review.author_id != user_id:
            raise PermissionError("You can only delete your own reviews")

        review.delete()
        self.review_repo.save(review)

        event = ReviewDeleted(
            aggregate_id=review_id,
            author_id=user_id,
            game_id=review.game_id,
        )

        await self.event_publisher.publish_event(
            topic="review-events",
            key=review_id,
            event={
                "event_id": event.event_id,
                "event_type": event.event_type,
                "aggregate_id": event.aggregate_id,
                "aggregate_type": event.aggregate_type,
                "occurred_at": event.occurred_at.isoformat(),
                "data": {
                    "author_id": event.author_id,
                    "game_id": event.game_id,
                }
            }
        )


class GetReviewsUseCase:
    
    def __init__(self, review_repo: ReviewRepositoryPort):
        self.review_repo = review_repo

    def execute(
        self,
        game_id: str,
        limit: int = 20,
        offset: int = 0,
        sort_by: str = "created_at",
        sort_order: str = "desc"
    ) -> List[Review]:
        return self.review_repo.find_by_game(
            game_id=game_id,
            limit=limit,
            offset=offset,
            sort_by=sort_by,
            sort_order=sort_order,
        )


class GetGameAverageRatingUseCase:
    
    def __init__(self, review_repo: ReviewRepositoryPort):
        self.review_repo = review_repo

    def execute(self, game_id: str) -> Dict[str, Any]:
        return self.review_repo.get_average_rating(game_id)


class ReportReviewUseCase:
   
    def __init__(
        self,
        review_repo: ReviewRepositoryPort,
        event_publisher: EventPublisherPort,
    ):
        self.review_repo = review_repo
        self.event_publisher = event_publisher

    async def execute(self, review_id: str, reporter_id: str, reason: str) -> None:
        review = self.review_repo.find_by_id(review_id)
        
        if not review:
            raise ValueError("Review not found")
        
        if review.author_id == reporter_id:
            raise ValueError("You cannot report your own review")

        report = review.add_report(reporter_id, reason)
        self.review_repo.save(review)

        event = ReviewReported(
            aggregate_id=report.id,
            reporter_id=reporter_id,
            review_id=review_id,
            reason=reason,
        )

        await self.event_publisher.publish_event(
            topic="review-events",
            key=review_id,
            event={
                "event_id": event.event_id,
                "event_type": event.event_type,
                "aggregate_id": event.aggregate_id,
                "aggregate_type": event.aggregate_type,
                "occurred_at": event.occurred_at.isoformat(),
                "data": {
                    "reporter_id": event.reporter_id,
                    "review_id": event.review_id,
                    "reason": event.reason,
                }
            }
        )


class ReactReviewUseCase:
    
    def __init__(
        self,
        review_repo: ReviewRepositoryPort,
        event_publisher: EventPublisherPort,
    ):
        self.review_repo = review_repo
        self.event_publisher = event_publisher

    async def execute(self, review_id: str, user_id: str, reaction_type: str) -> None:
        review = self.review_repo.find_by_id(review_id)
        
        if not review:
            raise ValueError("Review not found")
        
        if review.author_id == user_id:
            raise ValueError("You cannot react to your own review")

        if reaction_type.upper() == "LIKE":
            review.add_like()
        elif reaction_type.upper() == "DISLIKE":
            review.add_dislike()
        else:
            raise ValueError("Invalid reaction type. Use LIKE or DISLIKE")

        self.review_repo.save(review)

        event = ReviewReacted(
            aggregate_id=review_id,
            review_id=review_id,
            user_id=user_id,
            reaction_type=reaction_type.upper(),
        )

        await self.event_publisher.publish_event(
            topic="review-events",
            key=review_id,
            event={
                "event_id": event.event_id,
                "event_type": event.event_type,
                "aggregate_id": event.aggregate_id,
                "aggregate_type": event.aggregate_type,
                "occurred_at": event.occurred_at.isoformat(),
                "data": {
                    "review_id": event.review_id,
                    "user_id": event.user_id,
                    "reaction_type": event.reaction_type,
                }
            }
        )