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
# NB: OAuth2 wants `{"error": ...}` bodies — ticket 06 refines the response
# shape; this maps statuses so the happy/sad paths return the right codes now.
_STATUS_MAP: dict[type[Exception], int] = {
    UserAlreadyExistsError: status.HTTP_409_CONFLICT,
    UserNotFoundError: status.HTTP_404_NOT_FOUND,
    InvalidCredentialsError: status.HTTP_401_UNAUTHORIZED,
    InvalidTokenError: status.HTTP_401_UNAUTHORIZED,
    TokenReuseError: status.HTTP_401_UNAUTHORIZED,
    InactiveUserError: status.HTTP_403_FORBIDDEN,
    WeakPasswordError: 422,  # Unprocessable Content
    InvalidAuthorizationRequestError: status.HTTP_400_BAD_REQUEST,
    InvalidClientError: status.HTTP_401_UNAUTHORIZED,
    InvalidGrantError: status.HTTP_400_BAD_REQUEST,
    PkceError: status.HTTP_400_BAD_REQUEST,
}


def register_exception_handlers(app: FastAPI) -> None:
    for exc_type, status_code in _STATUS_MAP.items():
        app.add_exception_handler(exc_type, _make_handler(status_code))


def _make_handler(status_code: int):
    async def handler(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})

    return handler
