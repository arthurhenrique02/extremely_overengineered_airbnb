from pathlib import Path

# The auth-hosted login bundle (A2, ADR-0010). The GET /oauth2/authorize route
# now validates against the client registry before serving this file (so it
# needs a DB — exercised in the Docker component test); here we assert the
# static bundle itself, which auth serves on its own origin.
_LOGIN_UI = (
    Path(__file__).resolve().parents[2] / "login-ui" / "index.html"
)


def test_login_bundle_exists_and_posts_to_auth_origin():
    assert _LOGIN_UI.is_file()
    html = _LOGIN_UI.read_text(encoding="utf-8")
    assert '<form id="login"' in html
    assert 'action="/oauth2/authorize"' in html  # posts back to auth's origin
    assert 'type="password"' in html
