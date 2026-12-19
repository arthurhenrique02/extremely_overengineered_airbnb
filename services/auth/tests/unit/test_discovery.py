import httpx

from src.adapters.rest.well_known import build_discovery_document


def test_discovery_document_advertises_the_real_capabilities():
    doc = build_discovery_document(issuer="https://auth.local", id_token_alg="EdDSA")

    assert doc["issuer"] == "https://auth.local"
    assert doc["authorization_endpoint"] == "https://auth.local/oauth2/authorize"
    assert doc["token_endpoint"] == "https://auth.local/oauth2/token"
    assert doc["jwks_uri"] == "https://auth.local/.well-known/jwks.json"
    assert doc["response_types_supported"] == ["code"]
    assert "authorization_code" in doc["grant_types_supported"]
    assert doc["code_challenge_methods_supported"] == ["S256"]
    assert doc["id_token_signing_alg_values_supported"] == ["EdDSA"]
    assert "openid" in doc["scopes_supported"]


async def test_discovery_endpoint_served():
    # No DB needed for discovery, so skip lifespan (ASGITransport doesn't run it).
    from src.application.app import create_application

    transport = httpx.ASGITransport(app=create_application())
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        resp = await c.get("/.well-known/openid-configuration")
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_endpoint"].endswith("/oauth2/token")
    assert body["code_challenge_methods_supported"] == ["S256"]
