import os

# Fast hashing for tests — set before Settings is first read.
os.environ.setdefault("AUTH_ARGON2_TIME_COST", "1")
os.environ.setdefault("AUTH_ARGON2_MEMORY_COST", "8192")

import pytest  # noqa: E402
from auth_service.src.adapters.persistence.password_hasher import (  # noqa: E402
    Argon2PasswordHasher,
)
from auth_service.src.adapters.security.jwt_token import JwtTokenAdapter
from auth_service.src.adapters.security.password_policy import DefaultPasswordPolicy
from auth_service.src.application.use_cases.user_use_case import UserService

from tests.fakes.clock import FakeClock
from tests.fakes.repositories import (
    InMemoryRefreshTokenRepository,
    InMemoryUserRepository,
)

VALID_USER = {
    "name": "Arthur",
    "surname": "Henrique",
    "birth_date": "1990-01-15",
    "email": "arthur@example.com",
    "username": "arthur",
    "password": "secret123",
}


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


# --- Integration / component fixtures (real Cockroach via Testcontainers) ----


@pytest.fixture(scope="session")
def cockroach_url() -> str:
    """Start a single-node CockroachDB container and yield an async DSN."""
    import asyncio

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from testcontainers.core.container import DockerContainer
    from testcontainers.core.waiting_utils import wait_for_logs

    container = (
        DockerContainer("cockroachdb/cockroach:latest")
        .with_command("start-single-node --insecure")
        .with_exposed_ports(26257)
    )
    container.start()
    try:
        wait_for_logs(container, "CockroachDB node starting", timeout=90)
        host = container.get_container_host_ip()
        port = container.get_exposed_port(26257)
        # asyncpg connects plaintext by default; Cockroach --insecure accepts it.
        # NB: no `sslmode` param here — that is a libpq keyword asyncpg rejects.
        url = f"cockroachdb+asyncpg://root@{host}:{port}/defaultdb"

        async def _wait_ready() -> None:
            engine = create_async_engine(url)
            try:
                for _ in range(30):
                    try:
                        async with engine.connect() as conn:
                            await conn.execute(text("SELECT 1"))
                        return
                    except Exception:  # noqa: BLE001 - container still booting
                        await asyncio.sleep(1)
                raise RuntimeError("Cockroach did not become ready in time")
            finally:
                await engine.dispose()

        asyncio.run(_wait_ready())
        yield url
    finally:
        container.stop()


@pytest.fixture
async def client(cockroach_url: str):
    """App wired to the real Cockroach, with a clean schema per test."""
    import httpx
    from auth_service.src.adapters.persistence.database import DatabaseConfig
    from auth_service.src.adapters.persistence.models._sqlalchemy import Base
    from auth_service.src.application.app import create_application

    db = DatabaseConfig(database_url=cockroach_url)
    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    app = create_application()
    app.state.db = db  # bypass lifespan; use the test engine
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    await db.close()


@pytest.fixture
def service(clock: FakeClock) -> UserService:
    return UserService(
        users=InMemoryUserRepository(now=clock.now()),
        hasher=Argon2PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1),
        policy=DefaultPasswordPolicy(),
        tokens=JwtTokenAdapter(algorithm="EdDSA", kid="test"),
        refresh_tokens=InMemoryRefreshTokenRepository(),
        clock=clock,
        access_ttl_seconds=900,
        refresh_ttl_seconds=3600,
    )
