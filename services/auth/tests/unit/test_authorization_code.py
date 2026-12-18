from datetime import UTC, datetime
from uuid import uuid4

import pytest

from src.domain.exceptions import InvalidGrantError, PkceError
from src.domain.models.authorization_code import AuthorizationCode
from src.domain.services.authorization_code import validate_code_for_exchange

# RFC 7636 Appendix B pair.
RFC_VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
RFC_CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"

ISSUED_AT = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
BEFORE_EXPIRY = datetime(2026, 1, 1, 12, 0, 30, tzinfo=UTC)
AFTER_EXPIRY = datetime(2026, 1, 1, 12, 2, 0, tzinfo=UTC)


def _code(**overrides) -> AuthorizationCode:
    base = {
        "code": "abc123",
        "client_id": "bff",
        "user_id": uuid4(),
        "redirect_uri": "https://bff.local/callback",
        "code_challenge": RFC_CHALLENGE,
        "code_challenge_method": "S256",
        "scope": "openid",
        "nonce": "n-123",
        "expires_at": datetime(2026, 1, 1, 12, 1, 0, tzinfo=UTC),  # 60s TTL
        "used": False,
    }
    base.update(overrides)
    return AuthorizationCode(**base)


def _args(**overrides):
    base = {
        "client_id": "bff",
        "redirect_uri": "https://bff.local/callback",
        "code_verifier": RFC_VERIFIER,
        "now": BEFORE_EXPIRY,
    }
    base.update(overrides)
    return base


def test_valid_exchange_passes():
    validate_code_for_exchange(_code(), **_args())  # must not raise


def test_used_code_is_replay_and_raises():
    with pytest.raises(InvalidGrantError):
        validate_code_for_exchange(_code(used=True), **_args())


def test_expired_code_raises():
    with pytest.raises(InvalidGrantError):
        validate_code_for_exchange(_code(), **_args(now=AFTER_EXPIRY))


def test_client_mismatch_raises():
    with pytest.raises(InvalidGrantError):
        validate_code_for_exchange(_code(), **_args(client_id="someone-else"))


def test_redirect_uri_mismatch_raises():
    with pytest.raises(InvalidGrantError):
        validate_code_for_exchange(_code(), **_args(redirect_uri="https://evil.local/cb"))


def test_wrong_pkce_verifier_raises():
    with pytest.raises(PkceError):
        validate_code_for_exchange(_code(), **_args(code_verifier="wrong"))
