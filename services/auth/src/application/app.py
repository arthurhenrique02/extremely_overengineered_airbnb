from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.adapters.persistence.database import DatabaseConfig
from src.adapters.persistence.models._sqlalchemy.client import ClientModel
from src.adapters.rest.exception_handlers import (
    register_exception_handlers,
)
from src.application.config import configure_cors, configure_routes
from src.application.dependencies import get_hasher
from src.application.settings import Settings, get_settings


async def _seed_bff_client(db: DatabaseConfig, settings: Settings) -> None:
    """Upsert the seeded confidential BFF client (ADR-0008) if configured.

    No-op when no secret is set (don't seed a half-formed client) or the client
    already exists. Runs after migrations have created the tables.
    """
    if not settings.bff_client_secret:
        return
    async for session in db.get_session():
        if await session.get(ClientModel, settings.bff_client_id):
            return
        session.add(
            ClientModel(
                client_id=settings.bff_client_id,
                is_confidential=True,
                redirect_uris=settings.bff_redirect_uris,
                allowed_scopes=["openid"],
                client_secret_hash=get_hasher().hash_password(
                    settings.bff_client_secret
                ),
            )
        )
        await session.commit()
        return


@asynccontextmanager
async def lifespan(application: FastAPI):
    settings = get_settings()
    application.state.db = DatabaseConfig(
        database_url=settings.database_url,
        echo=settings.db_echo,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )
    try:
        await _seed_bff_client(application.state.db, settings)
        yield
    finally:
        await application.state.db.close()


def create_application() -> FastAPI:
    application = FastAPI(title="Auth Service", version="1.0.0", lifespan=lifespan)
    configure_cors(application)
    configure_routes(application)
    register_exception_handlers(application)
    return application


app = create_application()
