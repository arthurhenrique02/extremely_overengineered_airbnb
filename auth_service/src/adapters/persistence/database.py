from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


class DatabaseConfig:
    """Owns the async engine + session factory.

    URL and pool settings come from :class:`Settings` (injected by the
    composition root) — nothing is hardcoded. See ADR-0005.
    """

    def __init__(
        self,
        database_url: str,
        echo: bool = False,
        pool_size: int = 20,
        max_overflow: int = 0,
    ):
        self.engine = create_async_engine(
            database_url,
            echo=echo,
            future=True,
            pool_pre_ping=True,
            pool_size=pool_size,
            max_overflow=max_overflow,
        )

        self.async_session = async_sessionmaker(
            self.engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

    async def get_session(self) -> AsyncGenerator[AsyncSession, None]:
        """Yield a session, committing on success and rolling back on error.

        Note: when a path operation raises, FastAPI tears down this generator
        with ``GeneratorExit`` (not the original exception), so the success
        ``commit`` below does not run — security-critical writes that must
        survive an error path (refresh-token family revocation) are committed
        by their adapter method; see SqlAlchemyRefreshTokenRepository.revoke_family.
        """
        async with self.async_session() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def close(self) -> None:
        await self.engine.dispose()

    async def create_tables(self) -> None:
        """Create tables from metadata — convenience for tests only.

        Real environments use Alembic migrations (see ADR-0005).
        """
        from auth_service.src.adapters.persistence.models._sqlalchemy.base import Base

        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
