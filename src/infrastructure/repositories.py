from typing import Optional, List, Dict, Any
from sqlalchemy import select, func, and_, desc, asc
from sqlalchemy.orm import Session

from src.domain.entities import Review
from src.domain.value_objects import ReviewText, Sentiment, ReviewStatus, ReportStatus
from src.application.ports import ReviewRepositoryPort
from src.infrastructure.models import ReviewModel, ReactionModel, ReviewReportModel


class PostgresReviewRepository(ReviewRepositoryPort):
    
    def __init__(self, session: Session):
        self.session = session

    def save(self, review: Review) -> Review:
        stmt = select(ReviewModel).where(ReviewModel.id == review.id)
        result = self.session.execute(stmt)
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

        self.session.commit()
        self.session.refresh(db_review)

        for report in review._reports:
            stmt = select(ReviewReportModel).where(ReviewReportModel.id == report.id)
            result = self.session.execute(stmt)
            db_report = result.scalar_one_or_none()

            if not db_report:
                db_report = ReviewReportModel(
                    id=report.id,
                    review_id=report.review_id,
                    reporter_id=report.reporter_id,
                    reason=report.reason,
                    status=report.status.value,
                    created_at=report.created_at,
                    resolved_at=report.resolved_at,
                )
                self.session.add(db_report)
            else:
                db_report.status = report.status.value
                db_report.resolved_at = report.resolved_at

        self.session.commit()
        return review

    def find_by_id(self, review_id: str) -> Optional[Review]:
        stmt = select(ReviewModel).where(ReviewModel.id == review_id)
        result = self.session.execute(stmt)
        db_review = result.scalar_one_or_none()

        if not db_review:
            return None

        report_stmt = select(ReviewReportModel).where(ReviewReportModel.review_id == review_id)
        report_result = self.session.execute(report_stmt)
        db_reports = report_result.scalars().all()

        from src.domain.value_objects import ReviewReport
        reports = [
            ReviewReport(
                id=r.id,
                review_id=r.review_id,
                reporter_id=r.reporter_id,
                reason=r.reason,
                status=ReportStatus(r.status),
                created_at=r.created_at.isoformat(),
                resolved_at=r.resolved_at.isoformat() if r.resolved_at else None,
            )
            for r in db_reports
        ]

        return Review(
            id=db_review.id,
            author_id=db_review.author_id,
            game_id=db_review.game_id,
            text=ReviewText(value=db_review.text),
            sentiment=Sentiment(db_review.sentiment),
            status=ReviewStatus(db_review.status),
            like_count=db_review.like_count,
            dislike_count=db_review.dislike_count,
            created_at=db_review.created_at,
            edited_at=db_review.edited_at,
            reports=reports,
        )

    def find_by_game(
        self,
        game_id: str,
        limit: int = 20,
        offset: int = 0,
        sort_by: str = "created_at",
        sort_order: str = "desc"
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

        result = self.session.execute(stmt)
        db_reviews = result.scalars().all()

        reviews = []
        for r in db_reviews:
            report_stmt = select(ReviewReportModel).where(ReviewReportModel.review_id == r.id)
            report_result = self.session.execute(report_stmt)
            db_reports = report_result.scalars().all()

            from src.domain.value_objects import ReviewReport
            reports = [
                ReviewReport(
                    id=rep.id,
                    review_id=rep.review_id,
                    reporter_id=rep.reporter_id,
                    reason=rep.reason,
                    status=ReportStatus(rep.status),
                    created_at=rep.created_at.isoformat(),
                    resolved_at=rep.resolved_at.isoformat() if rep.resolved_at else None,
                )
                for rep in db_reports
            ]

            reviews.append(
                Review(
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
            )

        return reviews

    def find_by_author(self, author_id: str, limit: int = 20, offset: int = 0) -> List[Review]:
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

        result = self.session.execute(stmt)
        db_reviews = result.scalars().all()

        reviews = []
        for r in db_reviews:
            report_stmt = select(ReviewReportModel).where(ReviewReportModel.review_id == r.id)
            report_result = self.session.execute(report_stmt)
            db_reports = report_result.scalars().all()

            from src.domain.value_objects import ReviewReport
            reports = [
                ReviewReport(
                    id=rep.id,
                    review_id=rep.review_id,
                    reporter_id=rep.reporter_id,
                    reason=rep.reason,
                    status=ReportStatus(rep.status),
                    created_at=rep.created_at.isoformat(),
                    resolved_at=rep.resolved_at.isoformat() if rep.resolved_at else None,
                )
                for rep in db_reports
            ]

            reviews.append(
                Review(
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
            )

        return reviews

    def get_average_rating(self, game_id: str) -> Dict[str, Any]:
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
        total_result = self.session.execute(total_stmt)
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
        like_result = self.session.execute(like_stmt)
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
        dislike_result = self.session.execute(dislike_stmt)
        dislikes = dislike_result.scalar() or 0

        average = likes / total if total > 0 else None

        return {
            "game_id": game_id,
            "average_rating": average,
            "total_reviews": total,
            "likes": likes,
            "dislikes": dislikes,
        }

    def delete(self, review_id: str) -> None:
        stmt = select(ReviewModel).where(ReviewModel.id == review_id)
        result = self.session.execute(stmt)
        db_review = result.scalar_one_or_none()

        if db_review:
            db_review.status = ReviewStatus.DELETED.value
            self.session.commit()