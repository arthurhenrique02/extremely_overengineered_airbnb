from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.adapters.persistence.database import DatabaseConfig
from src.adapters.rest.exception_handlers import (
    register_exception_handlers,
)
from src.application.config import configure_cors, configure_routes
from src.application.settings import get_settings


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
