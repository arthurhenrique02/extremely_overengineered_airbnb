import pytest

pytestmark = pytest.mark.integration

USER = {
    "name": "Arthur",
    "surname": "Henrique",
    "birth_date": "1990-01-15",
    "email": "arthur@example.com",
    "username": "arthur",
    "password": "secret123",
}


async def _register(client, **overrides):
    return await client.post("/v1/auth/register", json={**USER, **overrides})


async def test_register_returns_201_and_hides_password(client):
    resp = await _register(client)
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == USER["email"]
    assert body["is_active"] is True
    assert "password" not in body


async def test_duplicate_register_conflicts(client):
    await _register(client)
    resp = await _register(client, username="other")
    assert resp.status_code == 409


# ROPC (/v1/auth/login) was removed in Slice B ticket 07. Token issuance +
# bearer-protected /users/me are now exercised through the authorization-code
# flow in test_oauth_flow.py; refresh rotation/reuse is unit-tested in
# test_refresh.py.


async def test_jwks_published(client):
    resp = await client.get("/.well-known/jwks.json")
    assert resp.status_code == 200
    keys = resp.json()["keys"]
    assert keys and keys[0]["use"] == "sig"
    assert "d" not in keys[0]  # no private material
