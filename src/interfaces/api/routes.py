from fastapi import APIRouter, Depends, Path, Body, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db
from src.core import errors
from src.infrastructure.repositories import PostgresReviewRepository
from src.infrastructure.kafka_producer import KafkaOutboxPublisher
from src.infrastructure.ownership_checker import HttpOwnershipChecker
from src.infrastructure.outbox import OutboxService
from src.application.use_cases import (
    PostReviewUseCase,
    EditReviewUseCase,
    DeleteReviewUseCase,
    GetReviewsUseCase,
    GetGameAverageRatingUseCase,
    ReportReviewUseCase,
    ReactReviewUseCase,
    ResolveReportUseCase,
    ListOpenReportsUseCase,
)
from src.application.ports import OwnershipCheckerPort
from src.application.dto import (
    CreateReviewRequest,
    EditReviewRequest,
    ReviewResponse,
    ReviewListResponse,
    AverageRatingResponse,
    ReportReviewRequest,
    ReactReviewRequest,
    ReportListResponse,
)
from src.interfaces.middleware.auth import get_current_user

router = APIRouter(prefix="/api/reviews", tags=["reviews"])

STAFF_ROLES = {"SUPPORT", "ADMIN"}


def get_review_repo(session: AsyncSession = Depends(get_db)):
    return PostgresReviewRepository(session)


def get_outbox_service(session: AsyncSession = Depends(get_db)):
    return OutboxService(session)


def get_kafka_publisher(outbox: OutboxService = Depends(get_outbox_service)):
    return KafkaOutboxPublisher(outbox)


def get_ownership_checker() -> OwnershipCheckerPort:
    return HttpOwnershipChecker(disable_retry=True)


def require_staff(current_user: dict = Depends(get_current_user)) -> dict:
    roles = set(current_user.get("roles") or [])
    if not roles & STAFF_ROLES:
        raise errors.permission_denied(
            "this action requires the SUPPORT or ADMIN role", reason="ROLE_REQUIRED"
        )
    return current_user


def _to_response(review) -> ReviewResponse:
    return ReviewResponse(
        id=review.id,
        author_id=review.author_id,
        game_id=review.game_id,
        text=review.text,
        sentiment=review.sentiment.value,
        status=review.status.value,
        like_count=review.like_count,
        dislike_count=review.dislike_count,
        created_at=review.created_at.isoformat(),
        edited_at=review.edited_at.isoformat() if review.edited_at else None,
    )


def _translate(exc: Exception) -> Exception:
    """Translate a use case's ValueError/PermissionError into an RFC 7807 AppError
    with a stable, machine-readable reason, without pushing HTTP concerns into the
    application layer."""
    message = str(exc)
    lowered = message.lower()

    if isinstance(exc, PermissionError):
        return errors.not_author(message)

    if isinstance(exc, ValueError):
        if "not found" in lowered:
            return errors.not_found(message, reason="NOT_FOUND")
        if "does not own" in lowered:
            return errors.not_owner(message)
        if "own review" in lowered:
            return errors.invalid_argument(message, reason="OWN_REVIEW_NOT_ALLOWED")
        if "too many reports" in lowered:
            return errors.failed_precondition(message, reason="TOO_MANY_REPORTS")
        if (
            "already deleted" in lowered
            or "cannot edit a deleted" in lowered
            or "cannot report a deleted" in lowered
        ):
            return errors.conflict(message, reason="REVIEW_ALREADY_DELETED")
        if "already resolved" in lowered:
            return errors.conflict(message, reason="REPORT_ALREADY_RESOLVED")
        if "words" in lowered:
            return errors.invalid_argument(message, reason="WORD_LIMIT_EXCEEDED")
        return errors.invalid_argument(message)

    return errors.internal(message)


@router.post("/", response_model=ReviewResponse, status_code=201)
async def create_review(
    request: CreateReviewRequest,
    current_user: dict = Depends(get_current_user),
    review_repo: PostgresReviewRepository = Depends(get_review_repo),
    kafka_publisher: KafkaOutboxPublisher = Depends(get_kafka_publisher),
    ownership_checker: OwnershipCheckerPort = Depends(get_ownership_checker),
):
    use_case = PostReviewUseCase(review_repo, kafka_publisher, ownership_checker)

    try:
        review = await use_case.execute(request, current_user["user_id"])
    except (ValueError, PermissionError) as e:
        raise _translate(e)

    return _to_response(review)


@router.put("/{review_id}", response_model=ReviewResponse)
async def edit_review(
    review_id: str = Path(..., description="Review ID"),
    request: EditReviewRequest = Body(...),
    current_user: dict = Depends(get_current_user),
    review_repo: PostgresReviewRepository = Depends(get_review_repo),
    kafka_publisher: KafkaOutboxPublisher = Depends(get_kafka_publisher),
):
    use_case = EditReviewUseCase(review_repo, kafka_publisher)

    try:
        review = await use_case.execute(review_id, request, current_user["user_id"])
    except (ValueError, PermissionError) as e:
        raise _translate(e)

    return _to_response(review)


@router.delete("/{review_id}", status_code=204)
async def delete_review(
    review_id: str = Path(..., description="Review ID"),
    current_user: dict = Depends(get_current_user),
    review_repo: PostgresReviewRepository = Depends(get_review_repo),
    kafka_publisher: KafkaOutboxPublisher = Depends(get_kafka_publisher),
):
    use_case = DeleteReviewUseCase(review_repo, kafka_publisher)

    try:
        await use_case.execute(review_id, current_user["user_id"])
    except (ValueError, PermissionError) as e:
        raise _translate(e)


@router.get("/game/{game_id}", response_model=ReviewListResponse)
async def get_game_reviews(
    game_id: str = Path(..., description="Game ID"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    sort_by: str = Query(
        "created_at", pattern="^(created_at|like_count|dislike_count)$"
    ),
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    review_repo: PostgresReviewRepository = Depends(get_review_repo),
):
    use_case = GetReviewsUseCase(review_repo)

    reviews = await use_case.execute(
        game_id=game_id,
        limit=limit,
        offset=offset,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    return ReviewListResponse(
        reviews=[_to_response(r) for r in reviews],
        total=len(reviews),
        page=offset // limit + 1,
        page_size=limit,
    )


@router.get("/game/{game_id}/rating", response_model=AverageRatingResponse)
async def get_game_rating(
    game_id: str = Path(..., description="Game ID"),
    review_repo: PostgresReviewRepository = Depends(get_review_repo),
):
    use_case = GetGameAverageRatingUseCase(review_repo)
    result = await use_case.execute(game_id)
    return AverageRatingResponse(**result)


@router.get("/reports", response_model=ReportListResponse)
async def list_open_reports(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(require_staff),
    review_repo: PostgresReviewRepository = Depends(get_review_repo),
):
    use_case = ListOpenReportsUseCase(review_repo)
    result = await use_case.execute(limit=limit, offset=offset)
    return ReportListResponse(**result)


@router.post("/{review_id}/report", status_code=201)
async def report_review(
    review_id: str = Path(..., description="Review ID"),
    request: ReportReviewRequest = Body(...),
    current_user: dict = Depends(get_current_user),
    review_repo: PostgresReviewRepository = Depends(get_review_repo),
    kafka_publisher: KafkaOutboxPublisher = Depends(get_kafka_publisher),
):
    use_case = ReportReviewUseCase(review_repo, kafka_publisher)

    try:
        await use_case.execute(review_id, current_user["user_id"], request.reason)
    except (ValueError, PermissionError) as e:
        raise _translate(e)

    return {"message": "Review reported successfully"}


@router.post("/{review_id}/react", status_code=200)
async def react_to_review(
    review_id: str = Path(..., description="Review ID"),
    request: ReactReviewRequest = Body(...),
    current_user: dict = Depends(get_current_user),
    review_repo: PostgresReviewRepository = Depends(get_review_repo),
    kafka_publisher: KafkaOutboxPublisher = Depends(get_kafka_publisher),
):
    use_case = ReactReviewUseCase(review_repo, kafka_publisher)

    try:
        await use_case.execute(
            review_id, current_user["user_id"], request.reaction_type
        )
    except (ValueError, PermissionError) as e:
        raise _translate(e)

    return {"message": f"Reaction {request.reaction_type} added successfully"}


@router.post("/{review_id}/reports/{report_id}/resolve", status_code=200)
async def resolve_report(
    review_id: str = Path(..., description="Review ID"),
    report_id: str = Path(..., description="Report ID"),
    delete_review: bool = Query(
        False, description="Delete the review as part of the resolution"
    ),
    current_user: dict = Depends(require_staff),
    review_repo: PostgresReviewRepository = Depends(get_review_repo),
    kafka_publisher: KafkaOutboxPublisher = Depends(get_kafka_publisher),
):
    """Support/Admin manually reviews a report and resolves it, optionally deleting
    the review if the resolution requires removal (requirement 1.7)."""
    use_case = ResolveReportUseCase(review_repo, kafka_publisher)

    try:
        review = await use_case.execute(
            review_id, report_id, current_user["user_id"], delete_review=delete_review
        )
    except (ValueError, PermissionError) as e:
        raise _translate(e)

    return _to_response(review)
