from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from src.adapters.rest import health, well_known
from src.adapters.rest.v1 import oauth as oauth_routes
from src.adapters.rest.v1 import user as user_routes
from src.application.settings import get_settings

# The auth-hosted login bundle (A2, ADR-0010), served on auth's own origin.
_LOGIN_UI_DIR = Path(__file__).resolve().parents[2] / "login-ui"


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
    # Serve the login bundle's static assets from auth's origin (A2, ADR-0010).
    # GET /oauth2/authorize is the validated entry point that serves index.html.
    application.mount(
        "/login-ui", StaticFiles(directory=_LOGIN_UI_DIR), name="login-ui"
    )
