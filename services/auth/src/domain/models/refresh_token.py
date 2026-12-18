from datetime import datetime

from pydantic import UUID4, BaseModel, ConfigDict


class RefreshToken(BaseModel):
    """A single issued refresh token in a rotation family.

    A login opens a family; each refresh rotates the current token (``used=True``)
    into a fresh successor sharing the same ``family_id``. Replaying a ``used``
    token revokes the whole family (reuse detection). See ADR-0004.
    """

    model_config = ConfigDict(from_attributes=True)

    jti: UUID4
    user_id: UUID4
    family_id: UUID4

    used: bool = False
    revoked: bool = False

    expires_at: datetime
    created_at: datetime | None = None
