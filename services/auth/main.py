"""Single ASGI entrypoint.

The real application (routes + DI + lifespan) is assembled in
`src.application.app`. This module just re-exports it so
`uvicorn main:app` (Dockerfile) and `uvicorn src.application.app:app`
run the exact same app.
"""

from src.application.app import app

__all__ = ["app"]
