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


async def test_login_me_and_bad_token(client):
    await _register(client)
    login = await client.post(
        "/v1/auth/login", json={"email": USER["email"], "password": USER["password"]}
    )
    assert login.status_code == 200
    access = login.json()["access_token"]

    me = await client.get("/v1/users/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200
    assert me.json()["email"] == USER["email"]

    bad = await client.get("/v1/users/me", headers={"Authorization": "Bearer nope"})
    assert bad.status_code == 401


async def test_bad_login_is_401(client):
    await _register(client)
    resp = await client.post(
        "/v1/auth/login", json={"email": USER["email"], "password": "wrong-password"}
    )
    assert resp.status_code == 401


async def test_refresh_rotation_and_reuse_detection(client):
    await _register(client)
    login = await client.post(
        "/v1/auth/login", json={"email": USER["email"], "password": USER["password"]}
    )
    first_refresh = login.json()["refresh_token"]

    rotated = await client.post(
        "/v1/auth/refresh", json={"refresh_token": first_refresh}
    )
    assert rotated.status_code == 200
    assert rotated.json()["refresh_token"] != first_refresh

    # replay the old refresh token -> reuse detected -> 401
    replay = await client.post(
        "/v1/auth/refresh", json={"refresh_token": first_refresh}
    )
    assert replay.status_code == 401

    # family revoked: even the rotated token no longer works
    after = await client.post(
        "/v1/auth/refresh", json={"refresh_token": rotated.json()["refresh_token"]}
    )
    assert after.status_code == 401


async def test_jwks_published(client):
    resp = await client.get("/.well-known/jwks.json")
    assert resp.status_code == 200
    keys = resp.json()["keys"]
    assert keys and keys[0]["use"] == "sig"
    assert "d" not in keys[0]  # no private material
