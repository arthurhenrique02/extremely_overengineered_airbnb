"""Single ASGI entrypoint.

The real application (routes + DI + lifespan) is assembled in
`auth_service.src.application.app`. This module just re-exports it so
`uvicorn main:app` (Dockerfile) and `uvicorn auth_service.src.application.app:app`
run the exact same app.
"""

from auth_service.src.application.app import app

__all__ = ["app"]
