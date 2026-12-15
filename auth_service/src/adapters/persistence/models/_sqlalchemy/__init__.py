"""Import all models so they register on ``Base.metadata``."""

from auth_service.src.adapters.persistence.models._sqlalchemy.base import Base
from auth_service.src.adapters.persistence.models._sqlalchemy.refresh_token import (
    RefreshTokenModel,
)
from auth_service.src.adapters.persistence.models._sqlalchemy.user import UserModel

__all__ = ["Base", "UserModel", "RefreshTokenModel"]
