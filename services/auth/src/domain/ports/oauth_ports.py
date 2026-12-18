from abc import ABC, abstractmethod

from src.domain.models.authorization_code import AuthorizationCode
from src.domain.models.client import Client


class ClientRepositoryPort(ABC):
    """Lookup of registered (seeded) OAuth2 clients."""

    @abstractmethod
    async def get_by_client_id(self, client_id: str) -> Client | None:
        pass


class AuthorizationCodeRepositoryPort(ABC):
    """Storage for single-use authorization codes."""

    @abstractmethod
    async def add(self, code: AuthorizationCode) -> None:
        pass

    @abstractmethod
    async def get_by_code(self, code: str) -> AuthorizationCode | None:
        pass

    @abstractmethod
    async def mark_used(self, code: str) -> None:
        """Consume a code so it cannot be exchanged again."""
        pass
