from uuid import uuid4

import pytest

from src.adapters.persistence.password_hasher import Argon2PasswordHasher
from src.adapters.security.jwt_token import JwtTokenAdapter
from src.application.use_cases.oauth_use_case import OAuthService
from src.domain.exceptions import (
    InvalidAuthorizationRequestError,
    InvalidClientError,
    InvalidGrantError,
    PkceError,
)
from src.domain.models.client import Client
from tests.fakes.clock import FakeClock
from tests.fakes.repositories import (
    InMemoryAuthorizationCodeRepository,
    InMemoryClientRepository,
    InMemoryRefreshTokenRepository,
)

# RFC 7636 Appendix B pair.
VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
REDIRECT = "https://bff.local/callback"
CLIENT_SECRET = "bff-super-secret"


@pytest.fixture
def hasher() -> Argon2PasswordHasher:
    return Argon2PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)


@pytest.fixture
def service(hasher: Argon2PasswordHasher) -> OAuthService:
    bff = Client(
        client_id="bff",
        is_confidential=True,
        redirect_uris=[REDIRECT],
        allowed_scopes=["openid"],
        client_secret_hash=hasher.hash_password(CLIENT_SECRET),
    )
    return OAuthService(
        clients=InMemoryClientRepository([bff]),
        codes=InMemoryAuthorizationCodeRepository(),
        hasher=hasher,
        tokens=JwtTokenAdapter(algorithm="EdDSA", kid="test"),
        refresh_tokens=InMemoryRefreshTokenRepository(),
        clock=FakeClock(),
        access_ttl_seconds=900,
        refresh_ttl_seconds=3600,
        code_ttl_seconds=60,
    )


async def _authorize(service: OAuthService, **overrides) -> str:
    args = {
        "user_id": uuid4(),
        "client_id": "bff",
        "redirect_uri": REDIRECT,
        "scope": "openid",
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
        "nonce": "n-123",
    }
    args.update(overrides)
    return await service.authorize(**args)


async def test_authorize_mints_a_code(service: OAuthService):
    code = await _authorize(service)
    assert code  # a non-empty opaque code


async def test_authorize_unknown_client_raises(service: OAuthService):
    with pytest.raises(InvalidAuthorizationRequestError):
        await _authorize(service, client_id="ghost")


async def test_authorize_bad_redirect_raises(service: OAuthService):
    with pytest.raises(InvalidAuthorizationRequestError):
        await _authorize(service, redirect_uri="https://evil.local/cb")


async def test_exchange_happy_returns_token_pair(service: OAuthService):
    code = await _authorize(service)
    pair = await service.exchange_code(
        client_id="bff",
        client_secret=CLIENT_SECRET,
        code=code,
        redirect_uri=REDIRECT,
        code_verifier=VERIFIER,
    )
    assert pair.access_token and pair.refresh_token


async def test_exchange_is_single_use(service: OAuthService):
    code = await _authorize(service)
    kwargs = {
        "client_id": "bff",
        "client_secret": CLIENT_SECRET,
        "code": code,
        "redirect_uri": REDIRECT,
        "code_verifier": VERIFIER,
    }
    await service.exchange_code(**kwargs)
    with pytest.raises(InvalidGrantError):
        await service.exchange_code(**kwargs)  # replay


async def test_exchange_wrong_verifier_raises(service: OAuthService):
    code = await _authorize(service)
    with pytest.raises(PkceError):
        await service.exchange_code(
            client_id="bff",
            client_secret=CLIENT_SECRET,
            code=code,
            redirect_uri=REDIRECT,
            code_verifier="wrong-verifier",
        )


async def test_validate_request_accepts_registered_client_and_redirect(service):
    await service.validate_authorization_request(
        "bff", REDIRECT, CHALLENGE, "S256"
    )  # must not raise


async def test_validate_request_unknown_client_raises(service):
    with pytest.raises(InvalidAuthorizationRequestError):
        await service.validate_authorization_request(
            "ghost", REDIRECT, CHALLENGE, "S256"
        )


async def test_validate_request_bad_redirect_raises(service):
    with pytest.raises(InvalidAuthorizationRequestError):
        await service.validate_authorization_request(
            "bff", "https://evil.local/cb", CHALLENGE, "S256"
        )


async def test_validate_request_missing_challenge_raises(service):
    with pytest.raises(InvalidAuthorizationRequestError):
        await service.validate_authorization_request("bff", REDIRECT, "", "S256")


async def test_validate_request_plain_method_raises(service):
    with pytest.raises(InvalidAuthorizationRequestError):
        await service.validate_authorization_request(
            "bff", REDIRECT, CHALLENGE, "plain"
        )


async def test_exchange_wrong_client_secret_raises(service: OAuthService):
    code = await _authorize(service)
    with pytest.raises(InvalidClientError):
        await service.exchange_code(
            client_id="bff",
            client_secret="not-the-secret",
            code=code,
            redirect_uri=REDIRECT,
            code_verifier=VERIFIER,
        )
