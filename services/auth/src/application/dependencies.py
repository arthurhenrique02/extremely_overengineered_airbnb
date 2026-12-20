from collections.abc import AsyncGenerator
from functools import lru_cache
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from src.adapters.clock import SystemClock
from src.adapters.persistence.password_hasher import Argon2PasswordHasher
from src.adapters.persistence.repository import (
    SqlAlchemyAuthorizationCodeRepository,
    SqlAlchemyClientRepository,
    SqlAlchemyRefreshTokenRepository,
    SqlAlchemyUserRepository,
)
from src.adapters.security.jwt_token import JwtTokenAdapter
from src.adapters.security.password_policy import DefaultPasswordPolicy
from src.application.settings import Settings, get_settings
from src.application.use_cases.oauth_use_case import OAuthService
from src.application.use_cases.user_use_case import UserService
from src.domain.exceptions import InvalidTokenError
from src.domain.models.user import User
from src.domain.ports.clock_port import ClockPort
from src.domain.ports.password_ports import (
    PasswordHashingPort,
    PasswordPolicyPort,
)
from src.domain.ports.token_ports import TokenPort

# Stateless singletons (shared across requests). The JWT adapter especially must
# be a singleton so the signing key and the published JWKS stay in sync.


@lru_cache
def get_token_adapter() -> TokenPort:
    s = get_settings()
    return JwtTokenAdapter(
        algorithm=s.jwt_algorithm,
        issuer=s.jwt_issuer,
        audience=s.jwt_audience,
        kid=s.jwt_kid,
        private_key_pem=s.jwt_private_key,
        public_key_pem=s.jwt_public_key,
        oidc_issuer=s.oidc_issuer,
    )


@lru_cache
def get_hasher() -> PasswordHashingPort:
    s = get_settings()
    return Argon2PasswordHasher(
        time_cost=s.argon2_time_cost,
        memory_cost=s.argon2_memory_cost,
        parallelism=s.argon2_parallelism,
    )


@lru_cache
def get_policy() -> PasswordPolicyPort:
    return DefaultPasswordPolicy()


@lru_cache
def get_clock() -> ClockPort:
    return SystemClock()


async def get_session(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """Per-request session from the app-scoped DatabaseConfig (set in lifespan)."""
    db = request.app.state.db
    async for session in db.get_session():
        yield session


def get_user_service(
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserService:
    return UserService(
        users=SqlAlchemyUserRepository(session),
        hasher=get_hasher(),
        policy=get_policy(),
        tokens=get_token_adapter(),
        refresh_tokens=SqlAlchemyRefreshTokenRepository(session),
        clock=get_clock(),
        access_ttl_seconds=settings.access_token_ttl_seconds,
        refresh_ttl_seconds=settings.refresh_token_ttl_seconds,
    )


def get_oauth_service(
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OAuthService:
    return OAuthService(
        clients=SqlAlchemyClientRepository(session),
        codes=SqlAlchemyAuthorizationCodeRepository(session),
        hasher=get_hasher(),
        tokens=get_token_adapter(),
        refresh_tokens=SqlAlchemyRefreshTokenRepository(session),
        clock=get_clock(),
        access_ttl_seconds=settings.access_token_ttl_seconds,
        refresh_ttl_seconds=settings.refresh_token_ttl_seconds,
        code_ttl_seconds=settings.oauth_code_ttl_seconds,
    )


_bearer = HTTPBearer(auto_error=True)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(_bearer)],
    service: Annotated[UserService, Depends(get_user_service)],
    tokens: Annotated[TokenPort, Depends(get_token_adapter)],
) -> User:
    claims = tokens.decode(credentials.credentials, expected_type="access")
    try:
        user_id = UUID(claims["sub"])
    except (KeyError, ValueError) as exc:
        raise InvalidTokenError("token subject is not a valid user id") from exc
    return await service.get_user(user_id)
