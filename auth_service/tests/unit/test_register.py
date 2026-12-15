import pytest
from auth_service.src.domain.exceptions import (
    UserAlreadyExistsError,
    WeakPasswordError,
)

from tests.conftest import VALID_USER


async def test_register_creates_active_user_with_hashed_password(service):
    user = await service.register_user(**VALID_USER)

    assert user.id is not None
    assert user.is_active is True
    assert user.email == VALID_USER["email"]
    assert user.password != VALID_USER["password"]  # stored hashed
    assert user.created_at is not None


async def test_register_duplicate_email_rejected(service):
    await service.register_user(**VALID_USER)
    dup = {**VALID_USER, "username": "another"}
    with pytest.raises(UserAlreadyExistsError):
        await service.register_user(**dup)


async def test_register_weak_password_rejected(service):
    weak = {**VALID_USER, "password": "short"}
    with pytest.raises(WeakPasswordError):
        await service.register_user(**weak)
