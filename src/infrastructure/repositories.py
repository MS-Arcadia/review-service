import uuid
from typing import Optional, List, Dict, Any
from sqlalchemy import select, func, and_, desc, asc
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entities import Review
from src.domain.value_objects import (
    ReviewText,
    Sentiment,
    ReviewStatus,
    ReportStatus,
    ReviewReport,
)
from src.application.ports import ReviewRepositoryPort
from src.infrastructure.models import ReviewModel, ReactionModel, ReviewReportModel


def _to_domain_report(r: ReviewReportModel) -> ReviewReport:
    return ReviewReport(
        id=r.id,
        review_id=r.review_id,
        reporter_id=r.reporter_id,
        reason=r.reason,
        status=ReportStatus(r.status),
        created_at=r.created_at.isoformat() if r.created_at else None,
        resolved_at=r.resolved_at.isoformat() if r.resolved_at else None,
    )


def _to_domain_review(r: ReviewModel, reports: List[ReviewReport]) -> Review:
    return Review(
        id=r.id,
        author_id=r.author_id,
        game_id=r.game_id,
        text=ReviewText(value=r.text),
        sentiment=Sentiment(r.sentiment),
        status=ReviewStatus(r.status),
        like_count=r.like_count,
        dislike_count=r.dislike_count,
        created_at=r.created_at,
        edited_at=r.edited_at,
        reports=reports,
    )


class PostgresReviewRepository(ReviewRepositoryPort):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def save(self, review: Review) -> Review:
        stmt = select(ReviewModel).where(ReviewModel.id == review.id)
        result = await self.session.execute(stmt)
        db_review = result.scalar_one_or_none()

        if db_review:
            db_review.text = review.text
            db_review.sentiment = review.sentiment.value
            db_review.status = review.status.value
            db_review.like_count = review.like_count
            db_review.dislike_count = review.dislike_count
            db_review.edited_at = review.edited_at
        else:
            db_review = ReviewModel(
                id=review.id,
                author_id=review.author_id,
                game_id=review.game_id,
                text=review.text,
                sentiment=review.sentiment.value,
                status=review.status.value,
                like_count=review.like_count,
                dislike_count=review.dislike_count,
                created_at=review.created_at,
                edited_at=review.edited_at,
            )
            self.session.add(db_review)

        await self.session.commit()
        await self.session.refresh(db_review)

        for report in review._reports:
            report_stmt = select(ReviewReportModel).where(
                ReviewReportModel.id == report.id
            )
            report_result = await self.session.execute(report_stmt)
            db_report = report_result.scalar_one_or_none()

            if not db_report:
                db_report = ReviewReportModel(
                    id=report.id,
                    review_id=report.review_id,
                    reporter_id=report.reporter_id,
                    reason=report.reason,
                    status=report.status.value,
                    resolved_at=report.resolved_at,
                )
                self.session.add(db_report)
            else:
                db_report.status = report.status.value
                db_report.resolved_at = report.resolved_at

        await self.session.commit()
        return review

    async def find_by_id(self, review_id: str) -> Optional[Review]:
        stmt = select(ReviewModel).where(ReviewModel.id == review_id)
        result = await self.session.execute(stmt)
        db_review = result.scalar_one_or_none()

        if not db_review:
            return None

        report_stmt = select(ReviewReportModel).where(
            ReviewReportModel.review_id == review_id
        )
        report_result = await self.session.execute(report_stmt)
        db_reports = report_result.scalars().all()

        reports = [_to_domain_report(r) for r in db_reports]
        return _to_domain_review(db_review, reports)

    async def find_by_game(
        self,
        game_id: str,
        limit: int = 20,
        offset: int = 0,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> List[Review]:
        sort_column = getattr(ReviewModel, sort_by, ReviewModel.created_at)
        sort_func = desc if sort_order == "desc" else asc

        stmt = (
            select(ReviewModel)
            .where(
                and_(
                    ReviewModel.game_id == game_id,
                    ReviewModel.status != ReviewStatus.DELETED.value,
                )
            )
            .order_by(sort_func(sort_column))
            .limit(limit)
            .offset(offset)
        )

        result = await self.session.execute(stmt)
        db_reviews = result.scalars().all()

        reviews = []
        for r in db_reviews:
            report_stmt = select(ReviewReportModel).where(
                ReviewReportModel.review_id == r.id
            )
            report_result = await self.session.execute(report_stmt)
            db_reports = report_result.scalars().all()
            reports = [_to_domain_report(rep) for rep in db_reports]
            reviews.append(_to_domain_review(r, reports))

        return reviews

    async def find_by_author(
        self, author_id: str, limit: int = 20, offset: int = 0
    ) -> List[Review]:
        stmt = (
            select(ReviewModel)
            .where(
                and_(
                    ReviewModel.author_id == author_id,
                    ReviewModel.status != ReviewStatus.DELETED.value,
                )
            )
            .order_by(desc(ReviewModel.created_at))
            .limit(limit)
            .offset(offset)
        )

        result = await self.session.execute(stmt)
        db_reviews = result.scalars().all()

        reviews = []
        for r in db_reviews:
            report_stmt = select(ReviewReportModel).where(
                ReviewReportModel.review_id == r.id
            )
            report_result = await self.session.execute(report_stmt)
            db_reports = report_result.scalars().all()
            reports = [_to_domain_report(rep) for rep in db_reports]
            reviews.append(_to_domain_review(r, reports))

        return reviews

    async def get_average_rating(self, game_id: str) -> Dict[str, Any]:
        total_stmt = (
            select(func.count())
            .select_from(ReviewModel)
            .where(
                and_(
                    ReviewModel.game_id == game_id,
                    ReviewModel.status != ReviewStatus.DELETED.value,
                )
            )
        )
        total_result = await self.session.execute(total_stmt)
        total = total_result.scalar() or 0

        like_stmt = (
            select(func.count())
            .select_from(ReviewModel)
            .where(
                and_(
                    ReviewModel.game_id == game_id,
                    ReviewModel.status != ReviewStatus.DELETED.value,
                    ReviewModel.sentiment == "LIKE",
                )
            )
        )
        like_result = await self.session.execute(like_stmt)
        likes = like_result.scalar() or 0

        dislike_stmt = (
            select(func.count())
            .select_from(ReviewModel)
            .where(
                and_(
                    ReviewModel.game_id == game_id,
                    ReviewModel.status != ReviewStatus.DELETED.value,
                    ReviewModel.sentiment == "DISLIKE",
                )
            )
        )
        dislike_result = await self.session.execute(dislike_stmt)
        dislikes = dislike_result.scalar() or 0

        average = likes / total if total > 0 else None

        return {
            "game_id": game_id,
            "average_rating": average,
            "total_reviews": total,
            "likes": likes,
            "dislikes": dislikes,
        }

    async def delete(self, review_id: str) -> None:
        stmt = select(ReviewModel).where(ReviewModel.id == review_id)
        result = await self.session.execute(stmt)
        db_review = result.scalar_one_or_none()

        if db_review:
            db_review.status = ReviewStatus.DELETED.value
            await self.session.commit()

    async def react(self, review_id: str, user_id: str, reaction_type: str) -> Review:
        """Record (or swap) a single reaction per (review_id, user_id) and recompute
        the review's like/dislike counters from the reactions table, so a retried or
        repeated request from the same user is never a double-count."""
        reaction_type = reaction_type.upper()

        stmt = select(ReactionModel).where(
            and_(
                ReactionModel.review_id == review_id,
                ReactionModel.user_id == user_id,
            )
        )
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            existing.reaction_type = reaction_type
        else:
            self.session.add(
                ReactionModel(
                    id=str(uuid.uuid4()),
                    review_id=review_id,
                    user_id=user_id,
                    reaction_type=reaction_type,
                )
            )
        await self.session.flush()

        like_count_stmt = (
            select(func.count())
            .select_from(ReactionModel)
            .where(
                and_(
                    ReactionModel.review_id == review_id,
                    ReactionModel.reaction_type == "LIKE",
                )
            )
        )
        dislike_count_stmt = (
            select(func.count())
            .select_from(ReactionModel)
            .where(
                and_(
                    ReactionModel.review_id == review_id,
                    ReactionModel.reaction_type == "DISLIKE",
                )
            )
        )
        like_count = (await self.session.execute(like_count_stmt)).scalar() or 0
        dislike_count = (await self.session.execute(dislike_count_stmt)).scalar() or 0

        review_stmt = select(ReviewModel).where(ReviewModel.id == review_id)
        db_review = (await self.session.execute(review_stmt)).scalar_one_or_none()
        if db_review is None:
            raise ValueError("Review not found")

        db_review.like_count = like_count
        db_review.dislike_count = dislike_count
        await self.session.commit()
        await self.session.refresh(db_review)

        report_stmt = select(ReviewReportModel).where(
            ReviewReportModel.review_id == review_id
        )
        db_reports = (await self.session.execute(report_stmt)).scalars().all()
        reports = [_to_domain_report(r) for r in db_reports]
        return _to_domain_review(db_review, reports)

    async def find_open_reports(
        self, limit: int = 20, offset: int = 0
    ) -> tuple[list[ReviewReport], int]:
        count_stmt = (
            select(func.count())
            .select_from(ReviewReportModel)
            .where(ReviewReportModel.status == ReportStatus.OPEN.value)
        )
        total = (await self.session.execute(count_stmt)).scalar() or 0

        stmt = (
            select(ReviewReportModel)
            .where(ReviewReportModel.status == ReportStatus.OPEN.value)
            .order_by(asc(ReviewReportModel.created_at))
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        db_reports = result.scalars().all()
        return [_to_domain_report(r) for r in db_reports], total
