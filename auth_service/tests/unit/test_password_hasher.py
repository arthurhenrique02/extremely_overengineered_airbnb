from auth_service.src.adapters.persistence.password_hasher import Argon2PasswordHasher

# small params keep the unit test fast
hasher = Argon2PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)


def test_hash_differs_from_plaintext():
    hashed = hasher.hash_password("secret123")
    assert hashed != "secret123"
    assert hashed.startswith("$argon2")


def test_verify_roundtrip():
    hashed = hasher.hash_password("secret123")
    assert hasher.verify_password("secret123", hashed) is True


def test_verify_wrong_password():
    hashed = hasher.hash_password("secret123")
    assert hasher.verify_password("wrong-password", hashed) is False
