from datetime import datetime
from typing import Annotated

from pydantic import UUID4, BaseModel, ConfigDict, EmailStr, Field


class User(BaseModel):
    """Domain user entity.

    Pydantic is kept as the domain model by decision (see ADR-0002). ``password``
    holds the *hashed* secret and is never serialized to the outside world — the
    REST layer returns a separate ``UserResponse`` that omits it. Timestamps are
    set by the database on persist, so they are optional at construction time.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID4

    name: Annotated[str, Field(min_length=1, max_length=100)]
    surname: Annotated[str, Field(min_length=1, max_length=100)]
    birth_date: Annotated[datetime, Field()]

    email: EmailStr
    username: Annotated[str, Field(min_length=3, max_length=50)]
    password: Annotated[str, Field(description="The hashed password of the user")]

    is_superuser: Annotated[bool, Field()] = False
    is_active: Annotated[bool, Field()] = False

    created_at: datetime | None = None
    updated_at: datetime | None = None
