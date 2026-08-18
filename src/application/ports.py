from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Optional, List, Dict, Any, Tuple
from src.domain.entities import Review

if TYPE_CHECKING:
    from src.domain.value_objects import ReviewReport


class ReviewRepositoryPort(ABC):
    @abstractmethod
    async def save(self, review: Review) -> Review:
        pass

    @abstractmethod
    async def find_by_id(self, review_id: str) -> Optional[Review]:
        pass

    @abstractmethod
    async def find_by_game(
        self,
        game_id: str,
        limit: int = 20,
        offset: int = 0,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> List[Review]:
        pass

    @abstractmethod
    async def find_by_author(
        self, author_id: str, limit: int = 20, offset: int = 0
    ) -> List[Review]:
        pass

    @abstractmethod
    async def get_average_rating(self, game_id: str) -> Dict[str, Any]:
        pass

    @abstractmethod
    async def delete(self, review_id: str) -> None:
        pass

    @abstractmethod
    async def react(self, review_id: str, user_id: str, reaction_type: str) -> Review:
        pass

    @abstractmethod
    async def find_open_reports(
        self, limit: int = 20, offset: int = 0
    ) -> Tuple[List["ReviewReport"], int]:
        pass


class EventPublisherPort(ABC):
    @abstractmethod
    async def publish_event(self, topic: str, key: str, event: Dict) -> None:
        pass


class OwnershipCheckerPort(ABC):
    @abstractmethod
    async def user_owns_game(self, user_id: str, game_id: str) -> bool:
        pass
