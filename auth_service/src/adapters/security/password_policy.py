from auth_service.src.domain.exceptions import WeakPasswordError
from auth_service.src.domain.ports.password_ports import PasswordPolicyPort


class DefaultPasswordPolicy(PasswordPolicyPort):
    """Minimum viable policy: length + at least one letter and one digit.

    Deliberately simple — breach-list checks (HIBP) are a later addition.
    """

    def __init__(self, min_length: int = 8):
        self.min_length = min_length

    def validate_password(self, password: str) -> bool:
        if len(password) < self.min_length:
            raise WeakPasswordError(
                f"password must be at least {self.min_length} characters"
            )
        if not any(c.isalpha() for c in password):
            raise WeakPasswordError("password must contain a letter")
        if not any(c.isdigit() for c in password):
            raise WeakPasswordError("password must contain a digit")
        return True
