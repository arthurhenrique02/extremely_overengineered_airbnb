import uuid

import pytest

from src.adapters.persistence.password_hasher import Argon2PasswordHasher
from src.adapters.security.jwt_token import JwtTokenAdapter
from src.adapters.security.password_policy import DefaultPasswordPolicy
from src.application.use_cases.oauth_use_case import OAuthService
from src.application.use_cases.user_use_case import UserService
from src.domain.exceptions import InvalidTokenError, TokenReuseError
from src.domain.models.client import Client
from tests.conftest import VALID_USER
from tests.fakes.clock import FakeClock
from tests.fakes.repositories import (
    InMemoryAuthorizationCodeRepository,
    InMemoryClientRepository,
    InMemoryRefreshTokenRepository,
    InMemoryUserRepository,
)

# RFC 7636 Appendix B pair — ROPC is gone, so the initial token pair is minted
# via the authorization-code flow (the only real path now).
VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
REDIRECT = "https://bff.local/callback"
SECRET = "bff-secret"


@pytest.fixture
async def ctx():
    """A UserService + an initial token pair minted via the OAuth flow, both
    sharing one refresh-token store and token adapter."""
    clock = FakeClock()
    tokens = JwtTokenAdapter(algorithm="EdDSA", kid="test")
    refresh_repo = InMemoryRefreshTokenRepository()
    hasher = Argon2PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)
    users = InMemoryUserRepository(now=clock.now())

    user_service = UserService(
        users=users,
        hasher=hasher,
        policy=DefaultPasswordPolicy(),
        tokens=tokens,
        refresh_tokens=refresh_repo,
        clock=clock,
        access_ttl_seconds=900,
        refresh_ttl_seconds=3600,
    )
    bff = Client(
        client_id="bff",
        is_confidential=True,
        redirect_uris=[REDIRECT],
        allowed_scopes=["openid"],
        client_secret_hash=hasher.hash_password(SECRET),
    )
    oauth = OAuthService(
        clients=InMemoryClientRepository([bff]),
        codes=InMemoryAuthorizationCodeRepository(),
        hasher=hasher,
        tokens=tokens,
        refresh_tokens=refresh_repo,
        clock=clock,
        access_ttl_seconds=900,
        refresh_ttl_seconds=3600,
        code_ttl_seconds=60,
    )
    created = await user_service.register_user(**VALID_USER)
    code = await oauth.authorize(
        user_id=created.id,
        client_id="bff",
        redirect_uri=REDIRECT,
        scope="openid",
        code_challenge=CHALLENGE,
        code_challenge_method="S256",
        nonce=None,
    )
    pair = await oauth.exchange_code(
        client_id="bff",
        client_secret=SECRET,
        code=code,
        redirect_uri=REDIRECT,
        code_verifier=VERIFIER,
    )
    return user_service, pair


async def test_refresh_rotates_token(ctx):
    service, pair = ctx
    rotated = await service.refresh(pair.refresh_token)
    assert rotated.refresh_token != pair.refresh_token
    assert rotated.access_token  # new access token issued


async def test_replay_of_rotated_token_detected_and_revokes_family(ctx):
    service, pair = ctx
    rotated = await service.refresh(pair.refresh_token)  # pair now "used"

    # replaying the old (already-rotated) token is reuse -> error
    with pytest.raises(TokenReuseError):
        await service.refresh(pair.refresh_token)

    # and the whole family is revoked: the rotated token no longer works either
    with pytest.raises(TokenReuseError):
        await service.refresh(rotated.refresh_token)


async def test_unknown_refresh_token_rejected(ctx):
    service, _pair = ctx
    # a validly-signed refresh token whose jti was never stored
    forged = service.tokens.issue_refresh_token(
        str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4()), expires_in=60
    )
    with pytest.raises(InvalidTokenError):
        await service.refresh(forged)
