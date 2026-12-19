from copy import deepcopy
from datetime import UTC, datetime

from pydantic import UUID4

from src.domain.exceptions import UserAlreadyExistsError, UserNotFoundError
from src.domain.models.authorization_code import AuthorizationCode
from src.domain.models.client import Client
from src.domain.models.refresh_token import RefreshToken
from src.domain.models.user import User
from src.domain.ports.oauth_ports import (
    AuthorizationCodeRepositoryPort,
    ClientRepositoryPort,
)
from src.domain.ports.token_ports import RefreshTokenRepositoryPort
from src.domain.ports.user_ports import UserRepositoryPort


class InMemoryUserRepository(UserRepositoryPort):
    """State-based fake of the user repository (classicist, no mocks)."""

    def __init__(self, now: datetime | None = None):
        self._users: dict[UUID4, User] = {}
        self._now = now or datetime.now(UTC)

    async def create(self, user: User) -> User:
        if await self.get_by_email(user.email):
            raise UserAlreadyExistsError(f"email '{user.email}' already exists")
        if await self.get_by_username(user.username):
            raise UserAlreadyExistsError(f"username '{user.username}' already exists")

        stored = user.model_copy(
            update={"created_at": self._now, "updated_at": self._now}
        )
        self._users[stored.id] = stored
        return deepcopy(stored)

    async def update(self, user_id: UUID4, user: User) -> User:
        if user_id not in self._users:
            raise UserNotFoundError(f"user '{user_id}' not found")
        stored = user.model_copy(update={"updated_at": self._now})
        self._users[user_id] = stored
        return deepcopy(stored)

    async def delete(self, user_id: UUID4) -> None:
        if user_id not in self._users:
            raise UserNotFoundError(f"user '{user_id}' not found")
        del self._users[user_id]

    async def get_by_id(self, user_id: UUID4) -> User | None:
        user = self._users.get(user_id)
        return deepcopy(user) if user else None

    async def get_by_email(self, email: str) -> User | None:
        for user in self._users.values():
            if user.email == email:
                return deepcopy(user)
        return None

    async def get_by_username(self, username: str) -> User | None:
        for user in self._users.values():
            if user.username == username:
                return deepcopy(user)
        return None

    async def exists(self, email: str) -> bool:
        return await self.get_by_email(email) is not None


class InMemoryRefreshTokenRepository(RefreshTokenRepositoryPort):
    """State-based fake of the refresh-token store."""

    def __init__(self):
        self._tokens: dict[UUID4, RefreshToken] = {}

    async def add(self, token: RefreshToken) -> None:
        self._tokens[token.jti] = token.model_copy(deep=True)

    async def get_by_jti(self, jti: UUID4) -> RefreshToken | None:
        token = self._tokens.get(jti)
        return token.model_copy(deep=True) if token else None

    async def mark_used(self, jti: UUID4) -> None:
        token = self._tokens.get(jti)
        if token:
            self._tokens[jti] = token.model_copy(update={"used": True})

    async def revoke_family(self, family_id: UUID4) -> None:
        for jti, token in self._tokens.items():
            if token.family_id == family_id:
                self._tokens[jti] = token.model_copy(update={"revoked": True})


class InMemoryClientRepository(ClientRepositoryPort):
    """State-based fake of the (seeded) client registry."""

    def __init__(self, clients: list[Client] | None = None):
        self._clients: dict[str, Client] = {c.client_id: c for c in (clients or [])}

    async def get_by_client_id(self, client_id: str) -> Client | None:
        client = self._clients.get(client_id)
        return client.model_copy(deep=True) if client else None


class InMemoryAuthorizationCodeRepository(AuthorizationCodeRepositoryPort):
    """State-based fake of the single-use authorization-code store."""

    def __init__(self):
        self._codes: dict[str, AuthorizationCode] = {}

    async def add(self, code: AuthorizationCode) -> None:
        self._codes[code.code] = code.model_copy(deep=True)

    async def get_by_code(self, code: str) -> AuthorizationCode | None:
        record = self._codes.get(code)
        return record.model_copy(deep=True) if record else None

    async def mark_used(self, code: str) -> None:
        record = self._codes.get(code)
        if record:
            self._codes[code] = record.model_copy(update={"used": True})
