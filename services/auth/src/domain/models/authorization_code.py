from datetime import datetime

from pydantic import UUID4, BaseModel, ConfigDict


class AuthorizationCode(BaseModel):
    """A short-lived, single-use OAuth2 authorization code (Slice B).

    Minted at ``/authorize`` after the user authenticates, exchanged once at
    ``/token`` for tokens. Bound to the PKCE ``code_challenge``, the
    ``redirect_uri`` and the ``client_id`` it was issued for; carries the OIDC
    ``nonce`` through to the ``id_token``.
    """

    model_config = ConfigDict(from_attributes=True)

    code: str
    client_id: str
    user_id: UUID4
    redirect_uri: str
    code_challenge: str
    code_challenge_method: str
    scope: str
    nonce: str | None = None

    expires_at: datetime
    used: bool = False
    created_at: datetime | None = None

    def is_expired(self, now: datetime) -> bool:
        return now >= self.expires_at
