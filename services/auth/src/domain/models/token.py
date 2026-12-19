from pydantic import BaseModel


class TokenPair(BaseModel):
    """The access + refresh tokens returned by login/refresh.

    ``id_token`` is set only by the OIDC authorization-code exchange (Slice B);
    login/refresh leave it ``None``.
    """

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # access-token TTL in seconds
    id_token: str | None = None
