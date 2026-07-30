import pytest
from httpx import AsyncClient, ASGITransport

from src.main import app
from src.core.database import get_db
from src.interfaces.middleware.auth import get_current_user
from src.interfaces.api.routes import get_ownership_checker
from src.infrastructure.ownership_checker import MockOwnershipChecker
from src.application.ports import OwnershipCheckerPort


# ============ Override Dependencies for Testing ============

def override_get_db(db_session):
    def _override():
        yield db_session
    return _override


async def override_get_current_user():
    return {
        "user_id": "user-456",
        "email": "test@example.com",
        "roles": ["BASIC_USER"],
    }


def override_ownership_checker():
    return MockOwnershipChecker(default_result=True)


# ============ Test User Story 1: Create Review ============

@pytest.mark.asyncio
async def test_create_review_success(
    db_session,
    sample_review_data,
    current_user,
):
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_ownership_checker] = override_ownership_checker
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/reviews/",
            json={
                "game_id": sample_review_data["game_id"],
                "text": sample_review_data["text"],
                "sentiment": sample_review_data["sentiment"],
            },
            headers={"Authorization": "Bearer fake-token"},
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["game_id"] == sample_review_data["game_id"]
        assert data["text"] == sample_review_data["text"]
        assert data["sentiment"] == sample_review_data["sentiment"]
        assert data["author_id"] == current_user["user_id"]
        assert data["status"] == "ACTIVE"
    
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_ownership_checker, None)


@pytest.mark.asyncio
async def test_edit_review_success(
    db_session,
    sample_review_data,
    current_user,
):
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_ownership_checker] = override_ownership_checker
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        create_response = await client.post(
            "/api/reviews/",
            json={
                "game_id": sample_review_data["game_id"],
                "text": sample_review_data["text"],
                "sentiment": sample_review_data["sentiment"],
            },
            headers={"Authorization": "Bearer fake-token"},
        )
        assert create_response.status_code == 201
        review_id = create_response.json()["id"]
        
        edit_response = await client.put(
            f"/api/reviews/{review_id}",
            json={
                "text": "Updated review text!",
                "sentiment": "DISLIKE",
            },
            headers={"Authorization": "Bearer fake-token"},
        )
        
        assert edit_response.status_code == 200
        data = edit_response.json()
        assert data["text"] == "Updated review text!"
        assert data["sentiment"] == "DISLIKE"
        assert data["status"] == "EDITED"
        assert data["edited_at"] is not None
    
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_ownership_checker, None)


@pytest.mark.asyncio
async def test_delete_review_success(
    db_session,
    sample_review_data,
    current_user,
):
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_ownership_checker] = override_ownership_checker
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        create_response = await client.post(
            "/api/reviews/",
            json={
                "game_id": sample_review_data["game_id"],
                "text": sample_review_data["text"],
                "sentiment": sample_review_data["sentiment"],
            },
            headers={"Authorization": "Bearer fake-token"},
        )
        assert create_response.status_code == 201
        review_id = create_response.json()["id"]
        
        delete_response = await client.delete(
            f"/api/reviews/{review_id}",
            headers={"Authorization": "Bearer fake-token"},
        )
        
        assert delete_response.status_code == 204
        
        list_response = await client.get(
            f"/api/reviews/game/{sample_review_data['game_id']}",
        )
        assert list_response.status_code == 200
        assert len(list_response.json()["reviews"]) == 0
    
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_ownership_checker, None)


# ============ Test User Story 3: View Reviews ============

@pytest.mark.asyncio
async def test_get_game_reviews(
    db_session,
    sample_review_data,
    current_user,
):
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_ownership_checker] = override_ownership_checker
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for i in range(3):
            response = await client.post(
                "/api/reviews/",
                json={
                    "game_id": sample_review_data["game_id"],
                    "text": f"Review {i+1}",
                    "sentiment": "LIKE" if i % 2 == 0 else "DISLIKE",
                },
                headers={"Authorization": "Bearer fake-token"},
            )
            assert response.status_code == 201
        
        response = await client.get(
            f"/api/reviews/game/{sample_review_data['game_id']}?limit=2&offset=0"
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data["reviews"]) == 2
        assert data["page"] == 1
        assert data["page_size"] == 2
    
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_ownership_checker, None)


@pytest.mark.asyncio
async def test_get_game_rating(
    db_session,
    sample_review_data,
    current_user,
):
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_ownership_checker] = override_ownership_checker
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for i in range(3):
            response = await client.post(
                "/api/reviews/",
                json={
                    "game_id": sample_review_data["game_id"],
                    "text": f"Review {i+1}",
                    "sentiment": "LIKE" if i < 2 else "DISLIKE",
                },
                headers={"Authorization": "Bearer fake-token"},
            )
            assert response.status_code == 201
        
        response = await client.get(
            f"/api/reviews/game/{sample_review_data['game_id']}/rating"
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["game_id"] == sample_review_data["game_id"]
        assert data["total_reviews"] == 3
        assert data["likes"] == 2
        assert data["dislikes"] == 1
        assert data["average_rating"] == 2/3
    
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_ownership_checker, None)


# ============ Test User Story 4: React to Reviews ============

@pytest.mark.asyncio
async def test_like_review(
    db_session,
    sample_review_data,
    current_user,
):
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_ownership_checker] = override_ownership_checker
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        create_response = await client.post(
            "/api/reviews/",
            json={
                "game_id": sample_review_data["game_id"],
                "text": sample_review_data["text"],
                "sentiment": sample_review_data["sentiment"],
            },
            headers={"Authorization": "Bearer fake-token"},
        )
        assert create_response.status_code == 201
        review_id = create_response.json()["id"]
        
        async def override_other_user():
            return {
                "user_id": "user-999",
                "email": "other@example.com",
                "roles": ["BASIC_USER"],
            }
        app.dependency_overrides[get_current_user] = override_other_user
        
        react_response = await client.post(
            f"/api/reviews/{review_id}/react",
            json={"reaction_type": "LIKE"},
            headers={"Authorization": "Bearer other-token"},
        )
        
        assert react_response.status_code == 200
        
        get_response = await client.get(
            f"/api/reviews/game/{sample_review_data['game_id']}",
        )
        reviews = get_response.json()["reviews"]
        assert reviews[0]["like_count"] == 1
    
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_ownership_checker, None)


@pytest.mark.asyncio
async def test_cannot_react_to_own_review(
    db_session,
    sample_review_data,
    current_user,
):
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_ownership_checker] = override_ownership_checker
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        create_response = await client.post(
            "/api/reviews/",
            json={
                "game_id": sample_review_data["game_id"],
                "text": sample_review_data["text"],
                "sentiment": sample_review_data["sentiment"],
            },
            headers={"Authorization": "Bearer fake-token"},
        )
        assert create_response.status_code == 201
        review_id = create_response.json()["id"]
        
        react_response = await client.post(
            f"/api/reviews/{review_id}/react",
            json={"reaction_type": "LIKE"},
            headers={"Authorization": "Bearer fake-token"},
        )
        
        assert react_response.status_code == 400
        assert "own review" in react_response.json()["detail"].lower()
    
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_ownership_checker, None)


# ============ Test Review Reporting ============

@pytest.mark.asyncio
async def test_report_review(
    db_session,
    sample_review_data,
    current_user,
):
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_ownership_checker] = override_ownership_checker
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        create_response = await client.post(
            "/api/reviews/",
            json={
                "game_id": sample_review_data["game_id"],
                "text": sample_review_data["text"],
                "sentiment": sample_review_data["sentiment"],
            },
            headers={"Authorization": "Bearer fake-token"},
        )
        assert create_response.status_code == 201
        review_id = create_response.json()["id"]
        
        async def override_other_user():
            return {
                "user_id": "user-999",
                "email": "other@example.com",
                "roles": ["BASIC_USER"],
            }
        app.dependency_overrides[get_current_user] = override_other_user
        
        report_response = await client.post(
            f"/api/reviews/{review_id}/report",
            json={"reason": "Offensive content"},
            headers={"Authorization": "Bearer other-token"},
        )
        
        assert report_response.status_code == 201
        assert "reported successfully" in report_response.json()["message"]
    
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_ownership_checker, None)


@pytest.mark.asyncio
async def test_cannot_report_own_review(
    db_session,
    sample_review_data,
    current_user,
):
    """Test that user cannot report their own review."""
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_ownership_checker] = override_ownership_checker
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        create_response = await client.post(
            "/api/reviews/",
            json={
                "game_id": sample_review_data["game_id"],
                "text": sample_review_data["text"],
                "sentiment": sample_review_data["sentiment"],
            },
            headers={"Authorization": "Bearer fake-token"},
        )
        assert create_response.status_code == 201
        review_id = create_response.json()["id"]
        
        report_response = await client.post(
            f"/api/reviews/{review_id}/report",
            json={"reason": "Offensive content"},
            headers={"Authorization": "Bearer fake-token"},
        )
        
        assert report_response.status_code == 400
        assert "your own" in report_response.json()["detail"].lower()
    
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_ownership_checker, None)