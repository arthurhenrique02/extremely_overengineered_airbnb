# Architecture Decision Records — auth_service

Per-service ADRs for the `auth_service` (IdP). Format is lightweight [MADR](https://adr.github.io/madr/).
See [0000-template.md](0000-template.md). PLANO-v2 §11 writes a flat `docs/adr/`; this
monorepo keeps ADRs **per service** under `docs/<service>/adr/`.

Lifecycle: `Proposed → Accepted → (Superseded by NNNN)`. Never edit an accepted ADR's
decision; supersede it with a new one.

| # | Title | Status |
|---|-------|--------|
| [0001](0001-hexagonal-architecture.md) | Hexagonal architecture (ports & adapters) | Accepted |
| [0002](0002-pydantic-domain-entity.md) | Pydantic model as the domain entity | Accepted |
| [0003](0003-asymmetric-jwt-jwks.md) | Asymmetric JWT (EdDSA/RS256) + JWKS | Accepted |
| [0004](0004-refresh-rotation-reuse-detection.md) | Refresh-token rotation + reuse detection | Accepted |
| [0005](0005-cockroachdb-sqlalchemy-alembic.md) | CockroachDB via async SQLAlchemy + Alembic | Accepted |
| [0006](0006-argon2id-params.md) | Argon2id password hashing parameters | Accepted |
| [0007](0007-test-strategy.md) | Test strategy (applies PLANO §12 to auth) | Accepted |
| [0008](0008-static-client-registration.md) | Seeded (static) client registration, not dynamic | Accepted |
| [0009](0009-id-token-audience-nonce.md) | id_token: audience separation + nonce | Accepted |
| [0010](0010-auth-hosted-login-ui.md) | Auth-hosted static login UI (A2) | Accepted |

Context: Slice A → [../fase-0-plan.md](../fase-0-plan.md); Slice B → [../slice-b-plan.md](../slice-b-plan.md).
ADRs 0008–0010 belong to Slice B.
