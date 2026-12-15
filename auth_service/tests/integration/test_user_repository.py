from datetime import datetime
from uuid import uuid4

import pytest
from auth_service.src.adapters.persistence.database import DatabaseConfig
from auth_service.src.adapters.persistence.models._sqlalchemy import Base
from auth_service.src.adapters.persistence.repository import SqlAlchemyUserRepository
from auth_service.src.domain.exceptions import UserAlreadyExistsError
from auth_service.src.domain.models.user import User

pytestmark = pytest.mark.integration


def _user(**overrides) -> User:
    base = dict(
        id=uuid4(),
        name="Arthur",
        surname="Henrique",
        birth_date=datetime(1990, 1, 15),
        email="arthur@example.com",
        username="arthur",
        password="hashed",
        is_active=True,
    )
    base.update(overrides)
    return User(**base)


@pytest.fixture
async def session(cockroach_url: str):
    db = DatabaseConfig(database_url=cockroach_url)
    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with db.async_session() as s:
        yield s
    await db.close()


async def test_create_persists_and_sets_server_timestamps(session):
    repo = SqlAlchemyUserRepository(session)
    created = await repo.create(_user())

    assert created.created_at is not None  # server_default applied
    fetched = await repo.get_by_email("arthur@example.com")
    assert fetched is not None
    assert fetched.id == created.id


async def test_duplicate_email_raises_domain_error(session):
    repo = SqlAlchemyUserRepository(session)
    await repo.create(_user())
    with pytest.raises(UserAlreadyExistsError):
        await repo.create(_user(id=uuid4(), username="other"))
