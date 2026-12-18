"""Domain-level exceptions.

Raised by the domain/application layers with no knowledge of HTTP. The REST
adapter maps them to status codes (see adapters/rest/exception_handlers.py).
"""


class DomainError(Exception):
    """Base class for all domain errors."""


class UserAlreadyExistsError(DomainError):
    """A user with the same unique field (email/username) already exists."""


class UserNotFoundError(DomainError):
    """The requested user does not exist."""


class InvalidCredentialsError(DomainError):
    """Authentication failed (unknown email or wrong password)."""


class InactiveUserError(DomainError):
    """The user account exists but is not active."""


class WeakPasswordError(DomainError):
    """The supplied password does not satisfy the password policy."""


class InvalidTokenError(DomainError):
    """A token is malformed, expired, or has an unexpected type."""


class TokenReuseError(DomainError):
    """A refresh token was replayed after rotation; its family is revoked."""
