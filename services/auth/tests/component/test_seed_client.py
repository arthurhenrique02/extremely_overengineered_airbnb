"""Regression: _seed_bff_client must UPSERT, not insert-once.

Docker-gated: needs a real Cockroach (Testcontainers) via `cockroach_url`.

The seed previously returned early when the client row existed, so a changed
`bff_redirect_uris` (e.g. adding the kind-gateway callback) never reached the
stored row — the BFF then hit "redirect_uri not registered" even though the env
was correct. This asserts a second seed with different redirect_uris updates the
existing row.
"""

import pytest

from src.adapters.persistence.database import DatabaseConfig
from src.adapters.persistence.models._sqlalchemy import Base
from src.adapters.persistence.models._sqlalchemy.client import ClientModel
from src.application.app import _seed_bff_client
from src.application.settings import Settings

pytestmark = pytest.mark.integration


def _settings(url: str, redirect_uris: list[str]) -> Settings:
    return Settings(
        database_url=url,
        bff_client_id="bff",
        bff_client_secret="seed-test-secret",
        bff_redirect_uris=redirect_uris,
    )


async def test_seed_updates_redirect_uris_on_existing_client(cockroach_url: str):
    db = DatabaseConfig(database_url=cockroach_url)
    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    try:
        # First boot: single callback.
        await _seed_bff_client(db, _settings(cockroach_url, ["http://localhost:3000/auth/callback"]))
        # Later boot: config changed to the dual list (gateway + local).
        dual = [
            "https://auth.airbnb.local:8443/auth/callback",
            "http://localhost:3000/auth/callback",
        ]
        await _seed_bff_client(db, _settings(cockroach_url, dual))

        gateway_cb = "https://auth.airbnb.local:8443/auth/callback"
        async for session in db.get_session():
            client = await session.get(ClientModel, "bff")
            assert client is not None
            # The new gateway callback must now be registered on the stored row.
            assert gateway_cb in client.redirect_uris
            assert set(client.redirect_uris) == set(dual)
            break
    finally:
        await db.close()
