from typing import Annotated

from auth_service.src.application.dependencies import (
    get_current_user,
    get_user_service,
)
from auth_service.src.application.use_cases.user_use_case import UserService
from auth_service.src.domain.models.user import User
from fastapi import APIRouter, Depends, status

from .DTOs.user import (
    RefreshRequest,
    TokenResponse,
    UserAuthRequest,
    UserRegisterRequest,
    UserResponse,
)

router = APIRouter(prefix="/v1", tags=["auth"])

ServiceDep = Annotated[UserService, Depends(get_user_service)]


@router.post(
    "/auth/register", status_code=status.HTTP_201_CREATED, response_model=UserResponse
)
async def register(body: UserRegisterRequest, service: ServiceDep) -> UserResponse:
    user = await service.register_user(**body.model_dump())
    return UserResponse.model_validate(user)


@router.post("/auth/login", response_model=TokenResponse)
async def login(body: UserAuthRequest, service: ServiceDep) -> TokenResponse:
    pair = await service.login(str(body.email), body.password)
    return TokenResponse(**pair.model_dump())


@router.post("/auth/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, service: ServiceDep) -> TokenResponse:
    pair = await service.refresh(body.refresh_token)
    return TokenResponse(**pair.model_dump())


@router.get("/users/me", response_model=UserResponse)
async def me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    return UserResponse.model_validate(current_user)
