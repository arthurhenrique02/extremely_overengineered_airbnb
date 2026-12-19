"""Component test for the full OAuth2 authorization-code + PKCE flow (ticket 02).

Docker-gated: needs a real Cockroach (Testcontainers) via `cockroach_url`. Runs
in CI / locally with Docker; it is skipped-by-absence in environments without it.
Drives the whole dance headless: register -> /oauth2/authorize -> follow the
redirect for the code -> /oauth2/token -> use the access token on /v1/users/me.
"""

import asyncio

import httpx
import pytest

pytestmark = pytest.mark.integration

# RFC 7636 Appendix B pair.
VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
REDIRECT = "https://bff.local/callback"
CLIENT_ID = "bff"
CLIENT_SECRET = "bff-super-secret"

USER = {
    "name": "Arthur",
    "surname": "Henrique",
    "birth_date": "1990-01-15",
    "email": "arthur@example.com",
    "username": "arthur",
    "password": "secret123",
}


@pytest.fixture
async def oauth_client(cockroach_url: str):
    """App on real Cockroach with the confidential BFF client seeded."""
    from src.adapters.persistence.database import DatabaseConfig
    from src.adapters.persistence.models._sqlalchemy import Base
    from src.adapters.persistence.models._sqlalchemy.client import ClientModel
    from src.adapters.persistence.password_hasher import Argon2PasswordHasher
    from src.application.app import create_application

    db = DatabaseConfig(database_url=cockroach_url)
    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    hasher = Argon2PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)
    async for session in db.get_session():
        session.add(
            ClientModel(
                client_id=CLIENT_ID,
                is_confidential=True,
                redirect_uris=[REDIRECT],
                allowed_scopes=["openid"],
                client_secret_hash=hasher.hash_password(CLIENT_SECRET),
            )
        )
        await session.commit()
        break

    app = create_application()
    app.state.db = db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", follow_redirects=False
    ) as c:
        yield c
    await db.close()


def _code_from_location(location: str) -> str:
    query = httpx.URL(location).params
    return query["code"]


async def _register_and_get_code(client) -> str:
    """Register the user and run /authorize, returning a fresh single-use code."""
    await client.post("/v1/auth/register", json=USER)
    authorize = await client.post(
        "/oauth2/authorize",
        data={
            "email": USER["email"],
            "password": USER["password"],
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT,
            "code_challenge": CHALLENGE,
            "code_challenge_method": "S256",
        },
    )
    return _code_from_location(authorize.headers["location"])


def _exchange_body(code: str, **overrides) -> dict:
    body = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT,
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "code_verifier": VERIFIER,
    }
    body.update(overrides)
    return body


async def test_full_code_pkce_flow_yields_usable_access_token(oauth_client):
    await oauth_client.post("/v1/auth/register", json=USER)

    authorize = await oauth_client.post(
        "/oauth2/authorize",
        data={
            "email": USER["email"],
            "password": USER["password"],
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT,
            "scope": "openid",
            "state": "xyz",
            "code_challenge": CHALLENGE,
            "code_challenge_method": "S256",
            "nonce": "n-1",
        },
    )
    assert authorize.status_code == 303
    location = authorize.headers["location"]
    assert location.startswith(REDIRECT)
    assert "state=xyz" in location
    code = _code_from_location(location)

    token = await oauth_client.post(
        "/oauth2/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT,
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "code_verifier": VERIFIER,
        },
    )
    assert token.status_code == 200
    access = token.json()["access_token"]
    assert token.json()["refresh_token"]

    me = await oauth_client.get(
        "/v1/users/me", headers={"Authorization": f"Bearer {access}"}
    )
    assert me.status_code == 200
    assert me.json()["email"] == USER["email"]


async def test_code_is_single_use(oauth_client):
    await oauth_client.post("/v1/auth/register", json=USER)
    authorize = await oauth_client.post(
        "/oauth2/authorize",
        data={
            "email": USER["email"],
            "password": USER["password"],
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT,
            "code_challenge": CHALLENGE,
            "code_challenge_method": "S256",
        },
    )
    code = _code_from_location(authorize.headers["location"])
    body = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT,
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "code_verifier": VERIFIER,
    }
    assert (await oauth_client.post("/oauth2/token", data=body)).status_code == 200
    # replay the same code -> rejected
    assert (await oauth_client.post("/oauth2/token", data=body)).status_code == 400


async def test_authorize_page_served_for_valid_request(oauth_client):
    resp = await oauth_client.get(
        "/oauth2/authorize",
        params={
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT,
            "code_challenge": CHALLENGE,
            "code_challenge_method": "S256",
        },
    )
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]


async def test_authorize_rejects_unknown_client(oauth_client):
    resp = await oauth_client.get(
        "/oauth2/authorize",
        params={
            "client_id": "ghost",
            "redirect_uri": REDIRECT,
            "code_challenge": CHALLENGE,
        },
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "invalid_request"


async def test_concurrent_exchange_yields_exactly_one_issuance(oauth_client):
    # Two concurrent exchanges of the SAME code race on the conditional
    # single-use UPDATE; exactly one must win (200), the other 400 invalid_grant.
    code = await _register_and_get_code(oauth_client)
    body = _exchange_body(code)
    r1, r2 = await asyncio.gather(
        oauth_client.post("/oauth2/token", data=body),
        oauth_client.post("/oauth2/token", data=body),
    )
    statuses = sorted([r1.status_code, r2.status_code])
    assert statuses == [200, 400]
    loser = r1 if r1.status_code == 400 else r2
    assert loser.json()["error"] == "invalid_grant"


async def test_token_wrong_client_secret_is_invalid_client(oauth_client):
    code = await _register_and_get_code(oauth_client)
    resp = await oauth_client.post(
        "/oauth2/token", data=_exchange_body(code, client_secret="nope")
    )
    assert resp.status_code == 401
    assert resp.json()["error"] == "invalid_client"


async def test_token_unknown_code_is_invalid_grant(oauth_client):
    await oauth_client.post("/v1/auth/register", json=USER)
    resp = await oauth_client.post(
        "/oauth2/token", data=_exchange_body("no-such-code")
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "invalid_grant"


async def test_wrong_verifier_rejected(oauth_client):
    await oauth_client.post("/v1/auth/register", json=USER)
    authorize = await oauth_client.post(
        "/oauth2/authorize",
        data={
            "email": USER["email"],
            "password": USER["password"],
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT,
            "code_challenge": CHALLENGE,
            "code_challenge_method": "S256",
        },
    )
    code = _code_from_location(authorize.headers["location"])
    token = await oauth_client.post(
        "/oauth2/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT,
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "code_verifier": "wrong-verifier",
        },
    )
    assert token.status_code == 400
