from abc import ABC, abstractmethod
from typing import Any

from pydantic import UUID4

from ..models.refresh_token import RefreshToken


class TokenPort(ABC):
    """Signs and verifies JWTs. Knows nothing about persistence.

    Access tokens are stateless; refresh tokens embed a ``jti``/``family_id``
    whose lifecycle is tracked by a RefreshTokenRepositoryPort (see ADR-0003/0004).
    """

    @abstractmethod
    def issue_access_token(
        self, subject: str, expires_in: int, extra_claims: dict | None = None
    ) -> str:
        """Sign a short-lived access token (``typ=access``)."""
        pass

    @abstractmethod
    def issue_refresh_token(
        self, subject: str, jti: str, family_id: str, expires_in: int
    ) -> str:
        """Sign a refresh token (``typ=refresh``) carrying ``jti`` and ``family_id``."""
        pass

    @abstractmethod
    def issue_id_token(
        self,
        subject: str,
        audience: str,
        nonce: str | None,
        auth_time: int,
        expires_in: int,
    ) -> str:
        """Sign an OIDC ``id_token``.

        Audience is the **client_id** (not the API audience) — see ADR-0009.
        """
        pass

    @abstractmethod
    def decode(self, token: str, expected_type: str | None = None) -> dict[str, Any]:
        """Verify signature/exp/iss/aud and return claims.

        Raises:
            InvalidTokenError: if invalid, expired, or ``typ`` != ``expected_type``.
        """
        pass

    @abstractmethod
    def get_jwks(self) -> dict[str, Any]:
        """Return the public JWKS document for token verification."""
        pass


class RefreshTokenRepositoryPort(ABC):
    """Server-side state for refresh-token rotation + reuse detection."""

    @abstractmethod
    async def add(self, token: RefreshToken) -> None:
        pass

    @abstractmethod
    async def get_by_jti(self, jti: UUID4) -> RefreshToken | None:
        pass

    @abstractmethod
    async def mark_used(self, jti: UUID4) -> None:
        """Flag a token as consumed (it has been rotated into a successor)."""
        pass

    @abstractmethod
    async def revoke_family(self, family_id: UUID4) -> None:
        """Revoke every token in a family — the response to a replay."""
        pass
