from datetime import datetime
from uuid import UUID

from auth_service.src.adapters.persistence.models._sqlalchemy.base import Base
from sqlalchemy import Boolean, DateTime, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column


class RefreshTokenModel(Base):
    """Server-side record backing refresh-token rotation + reuse detection."""

    __tablename__ = "refresh_tokens"

    jti: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), index=True, nullable=False
    )
    family_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), index=True, nullable=False
    )

    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
