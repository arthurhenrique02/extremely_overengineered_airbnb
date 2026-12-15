from auth_service.src.adapters.rest import health, well_known
from auth_service.src.adapters.rest.v1 import user as user_routes
from auth_service.src.application.settings import get_settings
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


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
