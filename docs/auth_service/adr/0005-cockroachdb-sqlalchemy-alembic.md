# 0005. CockroachDB via async SQLAlchemy + Alembic

- **Status:** Accepted
- **Date:** 2026-12-14
- **Deciders:** project owner

## Context

PLANO-v2 §2 sets CockroachDB as the OLTP store for every service (database-per-service), and §11
mandates Alembic for Python migrations. The existing code pointed at a `cockroachdb+asyncpg`
URL but (a) didn't depend on the dialect package, (b) hardcoded the URL with a libpq-style
`?sslmode=disable` that **asyncpg rejects**, and (c) had no migrations (tables were created from
metadata).

## Decision

- Connect with the **`sqlalchemy-cockroachdb`** dialect over **asyncpg**, async SQLAlchemy 2.0
  (`async_sessionmaker`, `create_async_engine`).
- Supply the URL and pool settings via `Settings` (pydantic-settings) — nothing hardcoded.
- No `sslmode` query param: asyncpg connects plaintext by default (local Cockroach runs
  `--insecure`); TLS for prod is configured via SQLAlchemy `connect_args` later.
- Schema is owned by **Alembic** (`alembic.ini` + `migrations/`, async `env.py` reading the URL
  from `Settings`). `DatabaseConfig.create_tables()` (metadata) is retained **for tests only**.
- Session lifecycle: `get_session` commits on success, rolls back on error (one exception —
  see [0004](0004-refresh-rotation-reuse-detection.md)).

## Consequences

- Real distributed-SQL semantics; migrations are versioned and reviewable.
- Unique-violation races surface as `IntegrityError`, translated to `UserAlreadyExistsError`
  (with a local rollback so the session stays usable).
- CockroachDB uses non-transactional DDL; Alembic notes this but single-statement migrations are fine.

## Alternatives considered

- **`postgresql+asyncpg`** against Cockroach — works (pg-wire compatible) but misses
  Cockroach-specific dialect handling (retryable errors, savepoints); the dedicated dialect is
  the better learning + correctness choice.
- **Metadata `create_all` as the real schema tool** — no history, no review; unacceptable outside tests.
