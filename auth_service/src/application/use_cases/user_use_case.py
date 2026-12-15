from datetime import datetime, timedelta
from uuid import UUID, uuid4

from auth_service.src.domain.exceptions import (
    InactiveUserError,
    InvalidCredentialsError,
    InvalidTokenError,
    TokenReuseError,
    UserAlreadyExistsError,
    UserNotFoundError,
)
from auth_service.src.domain.models.refresh_token import RefreshToken
from auth_service.src.domain.models.token import TokenPair
from auth_service.src.domain.models.user import User
from auth_service.src.domain.ports.clock_port import ClockPort
from auth_service.src.domain.ports.password_ports import (
    PasswordHashingPort,
    PasswordPolicyPort,
)
from auth_service.src.domain.ports.token_ports import (
    RefreshTokenRepositoryPort,
    TokenPort,
)
from auth_service.src.domain.ports.user_ports import UserRepositoryPort, UserUseCasePort
from pydantic import UUID4


class UserService(UserUseCasePort):
    """Application service orchestrating the auth use cases.

    Implements the UserUseCasePort and adds token-issuing flows (login/refresh)
    with rotation + reuse detection (ADR-0004).
    """

    def __init__(
        self,
        users: UserRepositoryPort,
        hasher: PasswordHashingPort,
        policy: PasswordPolicyPort,
        tokens: TokenPort,
        refresh_tokens: RefreshTokenRepositoryPort,
        clock: ClockPort,
        access_ttl_seconds: int,
        refresh_ttl_seconds: int,
    ):
        self.users = users
        self.hasher = hasher
        self.policy = policy
        self.tokens = tokens
        self.refresh_tokens = refresh_tokens
        self.clock = clock
        self.access_ttl = access_ttl_seconds
        self.refresh_ttl = refresh_ttl_seconds

    # --- UserUseCasePort ----------------------------------------------------

    async def register_user(
        self,
        name: str,
        surname: str,
        birth_date: str,
        email: str,
        username: str,
        password: str,
    ) -> User:
        self.policy.validate_password(password)  # raises WeakPasswordError

        if await self.users.get_by_email(email):
            raise UserAlreadyExistsError(f"email '{email}' already exists")
        if await self.users.get_by_username(username):
            raise UserAlreadyExistsError(f"username '{username}' already exists")

        user = User(
            id=uuid4(),
            name=name,
            surname=surname,
            birth_date=datetime.fromisoformat(birth_date),
            email=email,
            username=username,
            password=self.hasher.hash_password(password),
            is_active=True,  # email verification deferred (Slice B)
        )
        return await self.users.create(user)

    async def authenticate_user(self, email: str, password: str) -> User:
        user = await self.users.get_by_email(email)
        if user is None or not self.hasher.verify_password(password, user.password):
            raise InvalidCredentialsError("invalid email or password")
        if not user.is_active:
            raise InactiveUserError("user account is not active")
        return user

    async def get_user(self, user_id: UUID4) -> User:
        user = await self.users.get_by_id(user_id)
        if user is None:
            raise UserNotFoundError(f"user '{user_id}' not found")
        return user

    async def update_user(
        self,
        user_id: UUID4,
        name: str | None = None,
        surname: str | None = None,
        email: str | None = None,
        username: str | None = None,
    ) -> User:
        user = await self.get_user(user_id)
        updates = {
            k: v
            for k, v in {
                "name": name,
                "surname": surname,
                "email": email,
                "username": username,
            }.items()
            if v is not None
        }
        return await self.users.update(user_id, user.model_copy(update=updates))

    async def delete_user(self, user_id: UUID4) -> None:
        await self.users.delete(user_id)

    async def activate_user(self, user_id: UUID4) -> User:
        user = await self.get_user(user_id)
        return await self.users.update(
            user_id, user.model_copy(update={"is_active": True})
        )

    async def deactivate_user(self, user_id: UUID4) -> User:
        user = await self.get_user(user_id)
        return await self.users.update(
            user_id, user.model_copy(update={"is_active": False})
        )

    # --- token flows (login / refresh) --------------------------------------

    async def login(self, email: str, password: str) -> TokenPair:
        user = await self.authenticate_user(email, password)
        return await self._issue_pair(user.id)

    async def refresh(self, raw_refresh_token: str) -> TokenPair:
        claims = self.tokens.decode(raw_refresh_token, expected_type="refresh")
        jti = UUID(claims["jti"])

        record = await self.refresh_tokens.get_by_jti(jti)
        if record is None:
            raise InvalidTokenError("unknown refresh token")
        if record.revoked:
            # family already killed by a previous replay
            raise TokenReuseError("refresh token family is revoked")
        if record.used:
            # replay of an already-rotated token -> kill the whole family
            await self.refresh_tokens.revoke_family(record.family_id)
            raise TokenReuseError("refresh token reuse detected")
        if record.expires_at <= self.clock.now():
            raise InvalidTokenError("refresh token expired")

        await self.refresh_tokens.mark_used(jti)
        return await self._issue_pair(record.user_id, family_id=record.family_id)

    async def _issue_pair(
        self, user_id: UUID4, family_id: UUID | None = None
    ) -> TokenPair:
        family_id = family_id or uuid4()
        jti = uuid4()
        now = self.clock.now()

        await self.refresh_tokens.add(
            RefreshToken(
                jti=jti,
                user_id=user_id,
                family_id=family_id,
                expires_at=now + timedelta(seconds=self.refresh_ttl),
                created_at=now,
            )
        )

        access = self.tokens.issue_access_token(str(user_id), self.access_ttl)
        refresh = self.tokens.issue_refresh_token(
            str(user_id), str(jti), str(family_id), self.refresh_ttl
        )
        return TokenPair(
            access_token=access, refresh_token=refresh, expires_in=self.access_ttl
        )
