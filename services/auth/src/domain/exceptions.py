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


# --- OAuth2 / OIDC (Slice B) -------------------------------------------------


class PkceError(DomainError):
    """The PKCE ``code_verifier`` does not satisfy the stored ``code_challenge``
    (or an unsupported challenge method was used)."""


class InvalidClientError(DomainError):
    """The client is unknown or failed authentication (OAuth2 ``invalid_client``)."""


class InvalidAuthorizationRequestError(DomainError):
    """The ``/authorize`` request is malformed — unknown client, bad
    ``redirect_uri``, or unsupported params (OAuth2 ``invalid_request``)."""


class InvalidGrantError(DomainError):
    """The authorization code is unknown, used, expired, or does not match the
    client/redirect_uri it was issued for (OAuth2 ``invalid_grant``)."""
