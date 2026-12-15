from auth_service.src.domain.exceptions import (
    InactiveUserError,
    InvalidCredentialsError,
    InvalidTokenError,
    TokenReuseError,
    UserAlreadyExistsError,
    UserNotFoundError,
    WeakPasswordError,
)
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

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


def register_exception_handlers(app: FastAPI) -> None:
    for exc_type, status_code in _STATUS_MAP.items():
        app.add_exception_handler(exc_type, _make_handler(status_code))


def _make_handler(status_code: int):
    async def handler(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})

    return handler
