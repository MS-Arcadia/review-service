import uuid
from datetime import datetime, timezone
from typing import Optional, List

from src.domain.value_objects import (
    ReviewText,
    Sentiment,
    ReviewStatus,
    ReviewReport,
    ReportStatus,
)


class Review:
    def __init__(
        self,
        id: str,
        author_id: str,
        game_id: str,
        text: ReviewText,
        sentiment: Sentiment,
        status: ReviewStatus = ReviewStatus.ACTIVE,
        like_count: int = 0,
        dislike_count: int = 0,
        created_at: Optional[datetime] = None,
        edited_at: Optional[datetime] = None,
        reports: Optional[List[ReviewReport]] = None,
    ):
        self.id = id
        self.author_id = author_id
        self.game_id = game_id
        self._text = text
        self.sentiment = sentiment
        self.status = status
        self.like_count = like_count
        self.dislike_count = dislike_count
        self.created_at = created_at or datetime.now(timezone.utc).replace(tzinfo=None)
        self.edited_at = edited_at
        self._reports = reports or []
        self._validate_invariant()

    def _validate_invariant(self) -> None:
        if not self.author_id:
            raise ValueError("Author ID is required")
        if not self.game_id:
            raise ValueError("Game ID is required")
        if self.like_count < 0 or self.dislike_count < 0:
            raise ValueError("Counts cannot be negative")

    @property
    def text(self) -> str:
        return str(self._text)

    @text.setter
    def text(self, value: str) -> None:
        new_text = ReviewText(value=value)
        self._text = new_text
        self.edited_at = datetime.now(timezone.utc).replace(tzinfo=None)
        if self.status == ReviewStatus.ACTIVE:
            self.status = ReviewStatus.EDITED

    def edit(self, new_text: str) -> None:
        if self.status == ReviewStatus.DELETED:
            raise ValueError("Cannot edit a deleted review")
        self.text = new_text

    def delete(self) -> None:
        if self.status == ReviewStatus.DELETED:
            raise ValueError("Review already deleted")
        self.status = ReviewStatus.DELETED

    def add_like(self) -> None:
        self.like_count += 1

    def add_dislike(self) -> None:
        self.dislike_count += 1

    def add_report(self, reporter_id: str, reason: str) -> ReviewReport:
        if self.status == ReviewStatus.DELETED:
            raise ValueError("Cannot report a deleted review")
        if len(self._reports) >= 10:
            raise ValueError("Too many reports on this review")

        report = ReviewReport(
            id=str(uuid.uuid4()),
            review_id=self.id,
            reporter_id=reporter_id,
            reason=reason,
        )
        self._reports.append(report)
        return report

    def resolve_report(self, report_id: str, resolved_by: str) -> None:
        for report in self._reports:
            if report.id == report_id:
                if report.status != ReportStatus.OPEN:
                    raise ValueError("Report already resolved")
                report.status = ReportStatus.RESOLVED
                report.resolved_at = datetime.now(timezone.utc).replace(tzinfo=None)
                return
        raise ValueError("Report not found")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "author_id": self.author_id,
            "game_id": self.game_id,
            "text": self.text,
            "sentiment": self.sentiment.value,
            "status": self.status.value,
            "like_count": self.like_count,
            "dislike_count": self.dislike_count,
            "created_at": self.created_at.isoformat(),
            "edited_at": self.edited_at.isoformat() if self.edited_at else None,
            "reports": [r.dict() for r in self._reports],
        }
