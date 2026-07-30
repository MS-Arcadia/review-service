from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, Path, Body
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db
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
)
from src.interfaces.middleware.auth import get_current_user

router = APIRouter(prefix="/api/reviews", tags=["reviews"])


def get_review_repo(session: AsyncSession = Depends(get_db)):
    return PostgresReviewRepository(session)


def get_outbox_service(session: AsyncSession = Depends(get_db)):
    return OutboxService(session)


def get_kafka_publisher(outbox: OutboxService = Depends(get_outbox_service)):
    return KafkaOutboxPublisher(outbox)


def get_ownership_checker() -> OwnershipCheckerPort:
    return HttpOwnershipChecker(disable_retry=True)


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
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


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
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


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
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


@router.get("/game/{game_id}", response_model=ReviewListResponse)
async def get_game_reviews(
    game_id: str = Path(..., description="Game ID"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    sort_by: str = Query("created_at", pattern="^(created_at|like_count|dislike_count)$"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    review_repo: PostgresReviewRepository = Depends(get_review_repo),
):
    use_case = GetReviewsUseCase(review_repo)
    
    reviews = use_case.execute(
        game_id=game_id,
        limit=limit,
        offset=offset,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    
    return ReviewListResponse(
        reviews=[
            ReviewResponse(
                id=r.id,
                author_id=r.author_id,
                game_id=r.game_id,
                text=r.text,
                sentiment=r.sentiment.value,
                status=r.status.value,
                like_count=r.like_count,
                dislike_count=r.dislike_count,
                created_at=r.created_at.isoformat(),
                edited_at=r.edited_at.isoformat() if r.edited_at else None,
            )
            for r in reviews
        ],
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
    result = use_case.execute(game_id)
    return AverageRatingResponse(**result)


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
        return {"message": "Review reported successfully"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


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
        await use_case.execute(review_id, current_user["user_id"], request.reaction_type)
        return {"message": f"Reaction {request.reaction_type} added successfully"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))