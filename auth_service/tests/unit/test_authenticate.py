import pytest
from auth_service.src.domain.exceptions import (
    InactiveUserError,
    InvalidCredentialsError,
)

from tests.conftest import VALID_USER


async def test_authenticate_success(service):
    created = await service.register_user(**VALID_USER)
    user = await service.authenticate_user(VALID_USER["email"], VALID_USER["password"])
    assert user.id == created.id


async def test_authenticate_wrong_password(service):
    await service.register_user(**VALID_USER)
    with pytest.raises(InvalidCredentialsError):
        await service.authenticate_user(VALID_USER["email"], "wrong-password")


async def test_authenticate_unknown_email(service):
    with pytest.raises(InvalidCredentialsError):
        await service.authenticate_user("nobody@example.com", "secret123")


async def test_authenticate_inactive_user(service):
    created = await service.register_user(**VALID_USER)
    await service.deactivate_user(created.id)
    with pytest.raises(InactiveUserError):
        await service.authenticate_user(VALID_USER["email"], VALID_USER["password"])
