from uuid import uuid4

import jwt
import pytest

from src.adapters.persistence.password_hasher import Argon2PasswordHasher
from src.adapters.security.jwt_token import JwtTokenAdapter
from src.application.use_cases.oauth_use_case import OAuthService
from src.domain.models.client import Client
from tests.fakes.clock import FakeClock
from tests.fakes.repositories import (
    InMemoryAuthorizationCodeRepository,
    InMemoryClientRepository,
    InMemoryRefreshTokenRepository,
)

VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
REDIRECT = "https://bff.local/callback"
API_AUDIENCE = "airbnb-clients"
CLIENT_SECRET = "s3cret"


def _claims(token: str) -> dict:
    # Assert claim *construction*; signature verification is covered elsewhere.
    return jwt.decode(token, options={"verify_signature": False})


def test_adapter_issues_id_token_with_client_audience_and_nonce():
    adapter = JwtTokenAdapter(algorithm="EdDSA", audience=API_AUDIENCE, kid="test")
    sub = str(uuid4())
    token = adapter.issue_id_token(
        subject=sub, audience="bff", nonce="n-123", auth_time=1000, expires_in=900
    )
    claims = _claims(token)
    assert claims["sub"] == sub
    assert claims["aud"] == "bff"  # the client, not the API
    assert claims["nonce"] == "n-123"
    assert claims["auth_time"] == 1000


def test_id_token_iss_is_oidc_issuer_not_jwt_issuer():
    # Regression: the id_token `iss` must equal the public OIDC discovery issuer
    # URL, not the internal jwt_issuer. A mismatch makes openid-client reject the
    # token with OAUTH_JWT_CLAIM_COMPARISON_FAILED (BFF 500 on /auth/callback).
    adapter = JwtTokenAdapter(
        algorithm="EdDSA",
        issuer="auth-service",
        oidc_issuer="http://localhost:8000",
        audience=API_AUDIENCE,
        kid="test",
    )
    id_token = adapter.issue_id_token(
        subject=str(uuid4()), audience="bff", nonce=None, auth_time=1000, expires_in=900
    )
    access = adapter.issue_access_token(subject=str(uuid4()), expires_in=900)
    assert _claims(id_token)["iss"] == "http://localhost:8000"
    assert _claims(access)["iss"] == "auth-service"  # internal audience unchanged


@pytest.fixture
def service() -> OAuthService:
    hasher = Argon2PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)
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
        tokens=JwtTokenAdapter(algorithm="EdDSA", audience=API_AUDIENCE, kid="test"),
        refresh_tokens=InMemoryRefreshTokenRepository(),
        clock=FakeClock(),
        access_ttl_seconds=900,
        refresh_ttl_seconds=3600,
        code_ttl_seconds=60,
    )


async def test_exchange_returns_id_token_with_audience_separation(service):
    code = await service.authorize(
        user_id=uuid4(),
        client_id="bff",
        redirect_uri=REDIRECT,
        scope="openid",
        code_challenge=CHALLENGE,
        code_challenge_method="S256",
        nonce="nonce-xyz",
    )
    pair = await service.exchange_code(
        client_id="bff",
        client_secret=CLIENT_SECRET,
        code=code,
        redirect_uri=REDIRECT,
        code_verifier=VERIFIER,
    )
    assert pair.id_token

    id_claims = _claims(pair.id_token)
    access_claims = _claims(pair.access_token)

    assert id_claims["aud"] == "bff"  # id_token -> the client
    assert access_claims["aud"] == API_AUDIENCE  # access -> the API
    assert id_claims["aud"] != access_claims["aud"]  # audience separation
    assert id_claims["nonce"] == "nonce-xyz"  # nonce round-trips
