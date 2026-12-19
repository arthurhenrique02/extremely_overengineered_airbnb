from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from src.domain.exceptions import (
    InactiveUserError,
    InvalidAuthorizationRequestError,
    InvalidClientError,
    InvalidCredentialsError,
    InvalidGrantError,
    InvalidTokenError,
    PkceError,
    TokenReuseError,
    UserAlreadyExistsError,
    UserNotFoundError,
    WeakPasswordError,
)

# Domain error -> HTTP status. Everything else bubbles to a 500.
_STATUS_MAP: dict[type[Exception], int] = {
    UserAlreadyExistsError: status.HTTP_409_CONFLICT,
    UserNotFoundError: status.HTTP_404_NOT_FOUND,
    InvalidCredentialsError: status.HTTP_401_UNAUTHORIZED,
    InvalidTokenError: status.HTTP_401_UNAUTHORIZED,
    TokenReuseError: status.HTTP_401_UNAUTHORIZED,
    InactiveUserError: status.HTTP_403_FORBIDDEN,
    WeakPasswordError: 422,  # Unprocessable Content
}

# OAuth2/OIDC errors return the RFC 6749 `{"error": ...}` body, not `{"detail"}`.
_OAUTH_ERROR_MAP: dict[type[Exception], tuple[int, str]] = {
    InvalidAuthorizationRequestError: (status.HTTP_400_BAD_REQUEST, "invalid_request"),
    InvalidClientError: (status.HTTP_401_UNAUTHORIZED, "invalid_client"),
    InvalidGrantError: (status.HTTP_400_BAD_REQUEST, "invalid_grant"),
    PkceError: (status.HTTP_400_BAD_REQUEST, "invalid_grant"),
}


def oauth_error_payload(exc: Exception) -> tuple[int, dict]:
    """Map an OAuth2 domain error to (status, RFC 6749 error body)."""
    status_code, code = _OAUTH_ERROR_MAP[type(exc)]
    return status_code, {"error": code, "error_description": str(exc)}


def register_exception_handlers(app: FastAPI) -> None:
    for exc_type, status_code in _STATUS_MAP.items():
        app.add_exception_handler(exc_type, _make_handler(status_code))
    for exc_type in _OAUTH_ERROR_MAP:
        app.add_exception_handler(exc_type, _make_oauth_handler())


def _make_handler(status_code: int):
    async def handler(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})

    return handler


def _make_oauth_handler():
    async def handler(_request: Request, exc: Exception) -> JSONResponse:
        status_code, body = oauth_error_payload(exc)
        return JSONResponse(status_code=status_code, content=body)

    return handler
