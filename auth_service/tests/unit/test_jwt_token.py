import uuid

import pytest
from auth_service.src.adapters.security.jwt_token import JwtTokenAdapter
from auth_service.src.domain.exceptions import InvalidTokenError


@pytest.fixture(params=["EdDSA", "RS256"])
def adapter(request):
    return JwtTokenAdapter(algorithm=request.param, kid="test-key")


def test_access_token_roundtrip(adapter):
    token = adapter.issue_access_token("user-1", expires_in=60)
    claims = adapter.decode(token, expected_type="access")
    assert claims["sub"] == "user-1"
    assert claims["typ"] == "access"
    assert claims["iss"] == "auth-service"


def test_refresh_token_carries_jti_and_family(adapter):
    jti, fid = str(uuid.uuid4()), str(uuid.uuid4())
    token = adapter.issue_refresh_token("user-1", jti, fid, expires_in=60)
    claims = adapter.decode(token, expected_type="refresh")
    assert claims["jti"] == jti
    assert claims["fid"] == fid


def test_wrong_type_rejected(adapter):
    token = adapter.issue_access_token("user-1", expires_in=60)
    with pytest.raises(InvalidTokenError):
        adapter.decode(token, expected_type="refresh")


def test_expired_token_rejected(adapter):
    token = adapter.issue_access_token("user-1", expires_in=-1)
    with pytest.raises(InvalidTokenError):
        adapter.decode(token)


def test_tampered_signature_rejected(adapter):
    token = adapter.issue_access_token("user-1", expires_in=60)
    tampered = token[:-3] + ("aaa" if token[-3:] != "aaa" else "bbb")
    with pytest.raises(InvalidTokenError):
        adapter.decode(tampered)


def test_jwks_exposes_public_key(adapter):
    jwks = adapter.get_jwks()
    assert jwks["keys"]
    key = jwks["keys"][0]
    assert key["kid"] == "test-key"
    assert key["use"] == "sig"
    assert "d" not in key  # never leak the private component
