from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.adapters.rest import health, well_known
from src.adapters.rest.v1 import oauth as oauth_routes
from src.adapters.rest.v1 import user as user_routes
from src.application.settings import get_settings


def configure_cors(application: FastAPI) -> None:
    origins = get_settings().cors_origins
    application.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


def configure_routes(application: FastAPI) -> None:
    application.include_router(health.router)
    application.include_router(well_known.router)
    application.include_router(user_routes.router)
    application.include_router(oauth_routes.router)
