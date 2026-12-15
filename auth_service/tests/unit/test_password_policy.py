import pytest
from auth_service.src.adapters.security.password_policy import DefaultPasswordPolicy
from auth_service.src.domain.exceptions import WeakPasswordError

policy = DefaultPasswordPolicy(min_length=8)


def test_strong_password_passes():
    assert policy.validate_password("secret123") is True


@pytest.mark.parametrize(
    "password",
    ["short1", "nodigitshere", "12345678"],  # too short / no digit / no letter
)
def test_weak_password_rejected(password):
    with pytest.raises(WeakPasswordError):
        policy.validate_password(password)
