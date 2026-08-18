import uuid
from typing import List, Dict, Any
from src.domain.entities import Review
from src.domain.value_objects import ReviewText
from src.domain.events import (
    ReviewPosted,
    ReviewEdited,
    ReviewDeleted,
    ReviewReported,
    ReviewReacted,
    ReviewReportResolved,
)
from src.application.ports import (
    ReviewRepositoryPort,
    EventPublisherPort,
    OwnershipCheckerPort,
)
from src.application.dto import CreateReviewRequest, EditReviewRequest


def _envelope(event) -> Dict[str, Any]:
    """Build the platform's shared event envelope from a domain event."""
    base = {
        "event_id": event.event_id,
        "event_type": event.event_type,
        "schema_version": event.schema_version,
        "occurred_at": event.occurred_at.isoformat(),
        "producer": event.producer,
        "aggregate_type": event.aggregate_type,
        "aggregate_id": event.aggregate_id,
    }
    payload = {
        k: v
        for k, v in vars(event).items()
        if k
        not in (
            "event_id",
            "event_type",
            "schema_version",
            "occurred_at",
            "producer",
            "aggregate_type",
            "aggregate_id",
        )
    }
    base["payload"] = payload
    return base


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

        saved_review = await self.review_repo.save(review)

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
            event=_envelope(event),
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

    async def execute(
        self, review_id: str, request: EditReviewRequest, user_id: str
    ) -> Review:
        review = await self.review_repo.find_by_id(review_id)

        if not review:
            raise ValueError("Review not found")

        if review.author_id != user_id:
            raise PermissionError("You can only edit your own reviews")

        old_text = review.text
        review.edit(request.text)

        if request.sentiment and request.sentiment != review.sentiment:
            review.sentiment = request.sentiment

        saved_review = await self.review_repo.save(review)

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
            event=_envelope(event),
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
        review = await self.review_repo.find_by_id(review_id)

        if not review:
            raise ValueError("Review not found")

        if review.author_id != user_id:
            raise PermissionError("You can only delete your own reviews")

        review.delete()
        await self.review_repo.save(review)

        event = ReviewDeleted(
            aggregate_id=review_id,
            author_id=user_id,
            game_id=review.game_id,
        )

        await self.event_publisher.publish_event(
            topic="review-events",
            key=review_id,
            event=_envelope(event),
        )


class GetReviewsUseCase:
    def __init__(self, review_repo: ReviewRepositoryPort):
        self.review_repo = review_repo

    async def execute(
        self,
        game_id: str,
        limit: int = 20,
        offset: int = 0,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> List[Review]:
        return await self.review_repo.find_by_game(
            game_id=game_id,
            limit=limit,
            offset=offset,
            sort_by=sort_by,
            sort_order=sort_order,
        )


class GetGameAverageRatingUseCase:
    def __init__(self, review_repo: ReviewRepositoryPort):
        self.review_repo = review_repo

    async def execute(self, game_id: str) -> Dict[str, Any]:
        return await self.review_repo.get_average_rating(game_id)


class ReportReviewUseCase:
    def __init__(
        self,
        review_repo: ReviewRepositoryPort,
        event_publisher: EventPublisherPort,
    ):
        self.review_repo = review_repo
        self.event_publisher = event_publisher

    async def execute(self, review_id: str, reporter_id: str, reason: str) -> None:
        review = await self.review_repo.find_by_id(review_id)

        if not review:
            raise ValueError("Review not found")

        if review.author_id == reporter_id:
            raise ValueError("You cannot report your own review")

        report = review.add_report(reporter_id, reason)
        await self.review_repo.save(review)

        event = ReviewReported(
            aggregate_id=report.id,
            reporter_id=reporter_id,
            review_id=review_id,
            reason=reason,
        )

        await self.event_publisher.publish_event(
            topic="review-events",
            key=review_id,
            event=_envelope(event),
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
        review = await self.review_repo.find_by_id(review_id)

        if not review:
            raise ValueError("Review not found")

        if review.author_id == user_id:
            raise ValueError("You cannot react to your own review")

        reaction_type = reaction_type.upper()
        if reaction_type not in ("LIKE", "DISLIKE"):
            raise ValueError("Invalid reaction type. Use LIKE or DISLIKE")

        # Idempotent per (review_id, user_id): a repeat reaction swaps or no-ops,
        # it never double-counts.
        await self.review_repo.react(review_id, user_id, reaction_type)

        event = ReviewReacted(
            aggregate_id=review_id,
            review_id=review_id,
            user_id=user_id,
            reaction_type=reaction_type,
        )

        await self.event_publisher.publish_event(
            topic="review-events",
            key=review_id,
            event=_envelope(event),
        )


class ResolveReportUseCase:
    """Support/Admin manually resolves a report, optionally deleting the review."""

    def __init__(
        self,
        review_repo: ReviewRepositoryPort,
        event_publisher: EventPublisherPort,
    ):
        self.review_repo = review_repo
        self.event_publisher = event_publisher

    async def execute(
        self,
        review_id: str,
        report_id: str,
        resolved_by: str,
        delete_review: bool = False,
    ) -> Review:
        review = await self.review_repo.find_by_id(review_id)

        if not review:
            raise ValueError("Review not found")

        report = next((r for r in review._reports if r.id == report_id), None)
        if not report:
            raise ValueError("Report not found")

        reporter_id = report.reporter_id

        review.resolve_report(report_id, resolved_by)

        if delete_review and review.status.value != "DELETED":
            review.delete()

        saved_review = await self.review_repo.save(review)

        event = ReviewReportResolved(
            aggregate_id=report_id,
            review_id=review_id,
            report_id=report_id,
            resolved_by=resolved_by,
            review_deleted=delete_review,
            reporter_id=reporter_id,
        )

        await self.event_publisher.publish_event(
            topic="review-events",
            key=review_id,
            event=_envelope(event),
        )

        return saved_review


class ListOpenReportsUseCase:
    def __init__(self, review_repo: ReviewRepositoryPort):
        self.review_repo = review_repo

    async def execute(self, limit: int = 20, offset: int = 0) -> Dict[str, Any]:
        reports, total = await self.review_repo.find_open_reports(limit, offset)
        return {
            "reports": [report.model_dump() for report in reports],
            "total": total,
            "page": offset // limit + 1,
            "page_size": limit,
        }
