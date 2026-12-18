from sqlalchemy import ARRAY, Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from src.adapters.persistence.models._sqlalchemy.base import Base


class ClientModel(Base):
    __tablename__ = "clients"

    client_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    is_confidential: Mapped[bool] = mapped_column(Boolean, nullable=False)
    redirect_uris: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False)
    allowed_scopes: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False)
    client_secret_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)

    def __repr__(self) -> str:
        return f"<ClientModel(client_id={self.client_id})>"
