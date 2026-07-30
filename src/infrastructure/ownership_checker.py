import httpx
from typing import Optional
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from src.core.config import settings
from src.core.logging import logger
from src.application.ports import OwnershipCheckerPort
from src.interfaces.middleware.correlation import get_correlation_id, propagate_correlation_id


class HttpOwnershipChecker(OwnershipCheckerPort):

    def __init__(self, timeout: float = 5.0, disable_retry: bool = False):
        self.profile_service_url = settings.PROFILE_SERVICE_URL.rstrip("/")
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

    async def _check_ownership(self, user_id: str, game_id: str) -> bool:
        url = f"{self.profile_service_url}/api/profiles/{user_id}/owns/{game_id}"
        
        headers = {
            "Accept": "application/json",
        }
        propagate_correlation_id(headers)
        
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(url, headers=headers)
                
                if response.status_code == 200:
                    data = response.json()
                    owns = data.get("owns", False)
                    logger.debug(f"Ownership check for user {user_id}, game {game_id}: {owns}")
                    return owns
                    
                elif response.status_code == 404:
                    logger.warning(f"Profile or game not found: user={user_id}, game={game_id}")
                    return False
                    
                else:
                    logger.error(f"Profile service returned error {response.status_code}: {response.text}")
                    return False
                    
        except httpx.TimeoutException as e:
            logger.error(f"Timeout calling Profile Service: {e}")
            return False
        except httpx.HTTPError as e:
            logger.error(f"HTTP error calling Profile Service: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error calling Profile Service: {e}", exc_info=True)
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