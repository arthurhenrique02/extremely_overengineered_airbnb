"""Import all models so they register on ``Base.metadata``."""

from src.adapters.persistence.models._sqlalchemy.authorization_code import (
    AuthorizationCodeModel,
)
from src.adapters.persistence.models._sqlalchemy.base import Base
from src.adapters.persistence.models._sqlalchemy.client import ClientModel
from src.adapters.persistence.models._sqlalchemy.refresh_token import (
    RefreshTokenModel,
)
from src.adapters.persistence.models._sqlalchemy.user import UserModel

__all__ = [
    "Base",
    "UserModel",
    "RefreshTokenModel",
    "ClientModel",
    "AuthorizationCodeModel",
]
