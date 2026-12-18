from pydantic import BaseModel


class TokenPair(BaseModel):
    """The access + refresh tokens returned by login/refresh."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # access-token TTL in seconds
