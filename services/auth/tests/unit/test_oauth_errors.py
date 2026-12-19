import pytest

from src.adapters.rest.exception_handlers import oauth_error_payload
from src.domain.exceptions import (
    InvalidAuthorizationRequestError,
    InvalidClientError,
    InvalidGrantError,
    PkceError,
)


@pytest.mark.parametrize(
    ("exc", "status", "code"),
    [
        (InvalidAuthorizationRequestError("x"), 400, "invalid_request"),
        (InvalidClientError("x"), 401, "invalid_client"),
        (InvalidGrantError("x"), 400, "invalid_grant"),
        (PkceError("x"), 400, "invalid_grant"),  # PKCE failure maps to invalid_grant
    ],
)
def test_oauth_error_payload_uses_rfc6749_codes(exc, status, code):
    got_status, body = oauth_error_payload(exc)
    assert got_status == status
    assert body["error"] == code
    assert "error_description" in body
    assert "detail" not in body  # OAuth2 shape, not the generic domain-error shape
