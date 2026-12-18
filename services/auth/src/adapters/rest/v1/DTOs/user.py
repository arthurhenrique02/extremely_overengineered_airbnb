from datetime import datetime

from pydantic import UUID4, BaseModel, ConfigDict, EmailStr, Field


class UserRegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    surname: str = Field(..., min_length=1, max_length=100)
    birth_date: str = Field(..., description="Birth date in ISO format (YYYY-MM-DD)")
    email: EmailStr = Field(...)
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8)

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Arthur",
                "surname": "Henrique",
                "birth_date": "1990-01-15",
                "email": "arthur.henrique@example.com",
                "username": "arthurhenrique",
                "password": "secure_password_123",
            }
        }
    )


class UserAuthRequest(BaseModel):
    email: EmailStr = Field(..., description="User's email address")
    password: str = Field(..., description="User's password")


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., description="The refresh token to rotate")


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Access-token TTL in seconds")
    # Present only on the OIDC authorization-code exchange (Slice B).
    id_token: str | None = None


class UserUpdateRequest(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    surname: str | None = Field(None, min_length=1, max_length=100)
    email: EmailStr | None = Field(None)
    username: str | None = Field(None, min_length=3, max_length=50)


class UserResponse(BaseModel):
    """Public user projection — never includes the password hash."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID4
    name: str
    surname: str
    birth_date: datetime
    email: str
    username: str
    is_superuser: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime
