import httpx


async def test_authorize_serves_static_login_page_on_auth_origin():
    # GET /oauth2/authorize needs no DB, so skip lifespan (ASGITransport).
    from src.application.app import create_application

    transport = httpx.ASGITransport(app=create_application())
    async with httpx.AsyncClient(transport=transport, base_url="http://auth") as c:
        resp = await c.get(
            "/oauth2/authorize",
            params={
                "client_id": "bff",
                "redirect_uri": "https://bff.local/callback",
                "code_challenge": "abc",
            },
        )
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    body = resp.text
    assert '<form id="login"' in body
    assert 'action="/oauth2/authorize"' in body  # posts back to auth's origin
