from datetime import datetime, timedelta, timezone

import httpx
from jose import jwt
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from src.core.config import settings
from src.core.logging import logger
from src.application.ports import OwnershipCheckerPort
from src.interfaces.middleware.correlation import propagate_correlation_id


class HttpOwnershipChecker(OwnershipCheckerPort):
    """Asks catalog-service's entitlement endpoint whether a user may review a game.

    profile-service does not exist on this platform; ownership/entitlement is
    catalog-service's job (see catalog-service's
    ``GET /v1/games/{game_id}/entitlement``). A short-lived, self-signed service
    token is minted for the call, mirroring order-service's Anti-Corruption Layer
    towards the same service — the platform's JWT secret is symmetric, so any
    service able to verify a token can also issue one.
    """

    def __init__(self, timeout: float = 5.0, disable_retry: bool = False):
        self.catalog_service_url = settings.CATALOG_SERVICE_URL.rstrip("/")
        self.timeout = timeout
        self.disable_retry = disable_retry

    async def user_owns_game(self, user_id: str, game_id: str) -> bool:
        if self.disable_retry:
            return await self._check_ownership(user_id, game_id)

        return await self._check_ownership_with_retry(user_id, game_id)

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=1, max=5),
        retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
    )
    async def _check_ownership_with_retry(self, user_id: str, game_id: str) -> bool:
        return await self._check_ownership(user_id, game_id)

    def _service_token(self) -> str:
        now = datetime.now(timezone.utc)
        claims: dict = {
            "sub": "review-service",
            "role": "SUPPORT",
            "typ": "access",
            "scopes": ["catalog:read"],
            "iat": now,
            "exp": now + timedelta(minutes=2),
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
        }
        return jwt.encode(claims, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)

    async def _check_ownership(self, user_id: str, game_id: str) -> bool:
        url = f"{self.catalog_service_url}/v1/games/{game_id}/entitlement"

        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self._service_token()}",
        }
        propagate_correlation_id(headers)

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(
                    url, params={"user_id": user_id}, headers=headers
                )

                if response.status_code == 200:
                    data = response.json()
                    # ever_owned, not active: requirement 1.7 lets a user who has since
                    # refunded still review a game they once owned.
                    owns = bool(data.get("ever_owned", False))
                    logger.debug(
                        f"Ownership check for user {user_id}, game {game_id}: {owns}"
                    )
                    return owns

                elif response.status_code == 404:
                    logger.warning(f"Game not found: user={user_id}, game={game_id}")
                    return False

                else:
                    logger.error(
                        f"Catalog service returned error {response.status_code}: {response.text}"
                    )
                    return False

        except httpx.TimeoutException as e:
            logger.error(f"Timeout calling Catalog Service: {e}")
            return False
        except httpx.HTTPError as e:
            logger.error(f"HTTP error calling Catalog Service: {e}")
            return False
        except Exception as e:
            logger.error(
                f"Unexpected error calling Catalog Service: {e}", exc_info=True
            )
            return False


class MockOwnershipChecker(OwnershipCheckerPort):
    def __init__(self, default_result: bool = True):
        self.default_result = default_result
        self._overrides: dict = {}

    def set_override(self, user_id: str, game_id: str, result: bool) -> None:
        self._overrides[f"{user_id}:{game_id}"] = result

    async def user_owns_game(self, user_id: str, game_id: str) -> bool:
        key = f"{user_id}:{game_id}"
        return self._overrides.get(key, self.default_result)
