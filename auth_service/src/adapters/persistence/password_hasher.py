from auth_service.src.domain.ports.password_ports import PasswordHashingPort
from pwdlib.hashers.argon2 import Argon2Hasher


class Argon2PasswordHasher(PasswordHashingPort):
    """Argon2id hasher. Parameters are injected from settings (see ADR-0006)."""

    def __init__(
        self,
        time_cost: int = 2,
        memory_cost: int = 65536,
        parallelism: int = 1,
    ):
        self.hasher = Argon2Hasher(
            time_cost=time_cost,
            memory_cost=memory_cost,
            parallelism=parallelism,
        )

    def hash_password(self, password: str) -> str:
        return self.hasher.hash(password)

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        return self.hasher.verify(plain_password, hashed_password)
