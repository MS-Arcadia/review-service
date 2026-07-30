import pytest
from unittest.mock import AsyncMock

from src.domain.entities import Review
from src.domain.value_objects import ReviewText, Sentiment, ReviewStatus
from src.application.use_cases import (
    PostReviewUseCase,
    EditReviewUseCase,
    DeleteReviewUseCase,
    GetReviewsUseCase,
    GetGameAverageRatingUseCase,
    ReportReviewUseCase,
    ReactReviewUseCase,
)
from src.application.dto import CreateReviewRequest, EditReviewRequest


# ============ Test PostReviewUseCase ============

@pytest.mark.asyncio
async def test_post_review_use_case_success(
    mock_ownership_checker,
    mock_kafka_publisher,
    review_repo,
):
    request = CreateReviewRequest(
        game_id="game-789",
        text="Great game!",
        sentiment=Sentiment.LIKE,
    )
    user_id = "user-456"
    
    mock_ownership_checker.user_owns_game.return_value = True
    
    use_case = PostReviewUseCase(
        review_repo=review_repo,
        event_publisher=mock_kafka_publisher,
        ownership_checker=mock_ownership_checker,
    )
    
    review = await use_case.execute(request, user_id)
    
    assert review.author_id == user_id
    assert review.game_id == request.game_id
    assert review.text == request.text
    assert review.sentiment == request.sentiment
    assert review.status == ReviewStatus.ACTIVE
    
    mock_ownership_checker.user_owns_game.assert_called_once_with(user_id, request.game_id)
    mock_kafka_publisher.publish_event.assert_called_once()


@pytest.mark.asyncio
async def test_post_review_use_case_not_owner(
    mock_ownership_checker,
    mock_kafka_publisher,
    review_repo,
):
    request = CreateReviewRequest(
        game_id="game-789",
        text="Great game!",
        sentiment=Sentiment.LIKE,
    )
    user_id = "user-456"
    
    mock_ownership_checker.user_owns_game.return_value = False
    
    use_case = PostReviewUseCase(
        review_repo=review_repo,
        event_publisher=mock_kafka_publisher,
        ownership_checker=mock_ownership_checker,
    )
    
    with pytest.raises(ValueError, match="does not own"):
        await use_case.execute(request, user_id)
    
    mock_kafka_publisher.publish_event.assert_not_called()


# ============ Test EditReviewUseCase ============

@pytest.mark.asyncio
async def test_edit_review_use_case_success(
    mock_kafka_publisher,
    review_repo,
):
    review = Review(
        id="review-123",
        author_id="user-456",
        game_id="game-789",
        text=ReviewText(value="Original text"),
        sentiment=Sentiment.LIKE,
    )
    review_repo.save(review)
    
    request = EditReviewRequest(
        text="Updated text",
        sentiment=Sentiment.DISLIKE,
    )
    user_id = "user-456"
    
    use_case = EditReviewUseCase(
        review_repo=review_repo,
        event_publisher=mock_kafka_publisher,
    )
    
    edited_review = await use_case.execute("review-123", request, user_id)
    
    assert edited_review.text == "Updated text"
    assert edited_review.sentiment == Sentiment.DISLIKE
    assert edited_review.status == ReviewStatus.EDITED
    assert edited_review.edited_at is not None
    
    mock_kafka_publisher.publish_event.assert_called_once()


@pytest.mark.asyncio
async def test_edit_review_use_case_permission_denied(
    mock_kafka_publisher,
    review_repo,
):
    review = Review(
        id="review-123",
        author_id="user-456",
        game_id="game-789",
        text=ReviewText(value="Original text"),
        sentiment=Sentiment.LIKE,
    )
    review_repo.save(review)
    
    request = EditReviewRequest(text="Updated text")
    wrong_user_id = "user-999"
    
    use_case = EditReviewUseCase(
        review_repo=review_repo,
        event_publisher=mock_kafka_publisher,
    )
    
    with pytest.raises(PermissionError, match="own"):
        await use_case.execute("review-123", request, wrong_user_id)
    
    mock_kafka_publisher.publish_event.assert_not_called()


# ============ Test DeleteReviewUseCase ============

@pytest.mark.asyncio
async def test_delete_review_use_case_success(
    mock_kafka_publisher,
    review_repo,
):
    review = Review(
        id="review-123",
        author_id="user-456",
        game_id="game-789",
        text=ReviewText(value="Original text"),
        sentiment=Sentiment.LIKE,
    )
    review_repo.save(review)
    
    use_case = DeleteReviewUseCase(
        review_repo=review_repo,
        event_publisher=mock_kafka_publisher,
    )
    
    await use_case.execute("review-123", "user-456")
    
    deleted_review = review_repo.find_by_id("review-123")
    assert deleted_review.status == ReviewStatus.DELETED
    
    mock_kafka_publisher.publish_event.assert_called_once()


# ============ Test GetReviewsUseCase ============

@pytest.mark.asyncio
async def test_get_reviews_use_case(review_repo):
    for i in range(3):
        review = Review(
            id=f"review-{i}",
            author_id=f"user-{i}",
            game_id="game-789",
            text=ReviewText(value=f"Review {i}"),
            sentiment=Sentiment.LIKE if i % 2 == 0 else Sentiment.DISLIKE,
        )
        review_repo.save(review)
    
    use_case = GetReviewsUseCase(review_repo)
    reviews = use_case.execute("game-789", limit=2, offset=0)
    
    assert len(reviews) == 2
    assert reviews[0].game_id == "game-789"


# ============ Test GetGameAverageRatingUseCase ============

@pytest.mark.asyncio
async def test_get_average_rating_use_case(review_repo):
    reviews_data = [
        ("user-1", Sentiment.LIKE),
        ("user-2", Sentiment.LIKE),
        ("user-3", Sentiment.DISLIKE),
    ]
    for i, (user, sentiment) in enumerate(reviews_data):
        review = Review(
            id=f"review-{i}",
            author_id=user,
            game_id="game-789",
            text=ReviewText(value=f"Review {i}"),
            sentiment=sentiment,
        )
        review_repo.save(review)
    
    use_case = GetGameAverageRatingUseCase(review_repo)
    result = use_case.execute("game-789")
    
    assert result["total_reviews"] == 3
    assert result["likes"] == 2
    assert result["dislikes"] == 1
    assert result["average_rating"] == 2/3


# ============ Test ReportReviewUseCase ============

@pytest.mark.asyncio
async def test_report_review_use_case_success(
    mock_kafka_publisher,
    review_repo,
):
    review = Review(
        id="review-123",
        author_id="user-456",
        game_id="game-789",
        text=ReviewText(value="Original text"),
        sentiment=Sentiment.LIKE,
    )
    review_repo.save(review)

    use_case = ReportReviewUseCase(
        review_repo=review_repo,
        event_publisher=mock_kafka_publisher,
    )

    await use_case.execute("review-123", "user-999", "Offensive content")

    reported_review = review_repo.find_by_id("review-123")
    assert len(reported_review._reports) == 1
    assert reported_review._reports[0].reporter_id == "user-999"
    
    mock_kafka_publisher.publish_event.assert_called_once()


@pytest.mark.asyncio
async def test_report_own_review_use_case_fails(
    mock_kafka_publisher,
    review_repo,
):
    review = Review(
        id="review-123",
        author_id="user-456",
        game_id="game-789",
        text=ReviewText(value="Original text"),
        sentiment=Sentiment.LIKE,
    )
    review_repo.save(review)
    
    use_case = ReportReviewUseCase(
        review_repo=review_repo,
        event_publisher=mock_kafka_publisher,
    )
    
    with pytest.raises(ValueError, match="own review"):
        await use_case.execute("review-123", "user-456", "Offensive content")


# ============ Test ReactReviewUseCase ============

@pytest.mark.asyncio
async def test_react_review_use_case_like(
    mock_kafka_publisher,
    review_repo,
):
    review = Review(
        id="review-123",
        author_id="user-456",
        game_id="game-789",
        text=ReviewText(value="Original text"),
        sentiment=Sentiment.LIKE,
    )
    review_repo.save(review)
    
    use_case = ReactReviewUseCase(
        review_repo=review_repo,
        event_publisher=mock_kafka_publisher,
    )
    
    await use_case.execute("review-123", "user-999", "LIKE")
    
    reacted_review = review_repo.find_by_id("review-123")
    assert reacted_review.like_count == 1
    
    mock_kafka_publisher.publish_event.assert_called_once()


@pytest.mark.asyncio
async def test_react_to_own_review_fails(
    mock_kafka_publisher,
    review_repo,
):
    review = Review(
        id="review-123",
        author_id="user-456",
        game_id="game-789",
        text=ReviewText(value="Original text"),
        sentiment=Sentiment.LIKE,
    )
    review_repo.save(review)
    
    use_case = ReactReviewUseCase(
        review_repo=review_repo,
        event_publisher=mock_kafka_publisher,
    )
    
    with pytest.raises(ValueError, match="own review"):
        await use_case.execute("review-123", "user-456", "LIKE")