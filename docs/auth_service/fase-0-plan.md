# auth_service — Fase 0 (IdP real): assessment + plan

## Context

`PLANO-v2.md` §13 Fase 0 = close `auth_service` as a real IdP running locally
(OAuth2/OIDC/JWKS/refresh) with **rotas + use case + DI + Alembic + testes**, on
docker-compose + Cockroach. Pilar: AuthN · hexagonal · OAuth2. §15 (estado atual) names the
immediate next step as `register → login → me` running locally and tested, and flags the
current skeleton as "lógica incompleta". The test approach follows §12 (estratégia de testes).

This doc (a) assesses what exists vs stub vs missing, (b) lists bugs + security issues
found in the current code, (c) defines the work following §12's test strategy, sliced per the
decisions below, and (d) points to the ADRs under [`adr/`](adr/). Slice A + Slice B
**together deliver PLANO-v2 Fase 0**; the only auth item pushed beyond Fase 0 is gRPC
`ValidateToken` (PLANO §13 Fase 2). CI (GH Actions + Trivy/Cosign) is Fase 1 — out of scope here.

**Decisions:**
- **Incremental**: Slice A (fix + register/login/me + JWT + infra + tests) → Slice B (OAuth2/OIDC/JWKS-rotation) later.
- **Keep Pydantic as the domain entity** (pragmatic), but stop leaking the hash and fix server-set timestamps. See [ADR-0002](adr/0002-pydantic-domain-entity.md).
- **Asymmetric JWT + JWKS now** (EdDSA default / RS256 fallback, kid rotation). See [ADR-0003](adr/0003-asymmetric-jwt-jwks.md).
- **Test strategy = PLANO §12** (pyramid anchored on the hexagon), *not* TDD-everywhere: **test-first only for domain/use-case** (classicist, fakes via `Protocol`), **test-after for adapters/infra**, **spike-then-stabilize** for new tech. Integration on **real Cockroach via Testcontainers** (§12.6: container > mock de DB). Auth-specific (§12.4): unit-strong on JWKS + refresh rotation/reuse + PKCE, **ZAP (DAST)** on the OAuth flow, **Pact provider** for `ValidateToken`; **no** own E2E UI login, **no** load tests. See [ADR-0007](adr/0007-test-strategy.md).

---

## Current state

| Layer | File | State |
|---|---|---|
| Domain entity | `src/domain/models/user.py` | exists; Pydantic; carries hashed `password`; requires `created_at/updated_at` at construction (chicken-egg at register) |
| Ports | `src/domain/ports/user_ports.py`, `password_ports.py` | repo + usecase + hashing/policy/reset ports defined; **no token port** |
| Use case impl | — | **MISSING** (no `application/use_cases`) |
| Repository | `src/adapters/persistence/repository.py` | implemented; no commit; email-only uniqueness |
| Hasher | `src/adapters/persistence/password_hasher.py` | implemented; dead line + bad params |
| Token/JWT adapter | — | **MISSING** (pyjwt declared, unused) |
| DB setup | `src/adapters/persistence/database.py` | engine/session exist; hardcoded URL; no commit; Cockroach dialect dep missing |
| SQLAlchemy model | `src/adapters/persistence/models/_sqlalchemy/user.py` | implemented; `datetime.utcnow` deprecated |
| REST router | `src/adapters/rest/v1/user.py` | **EMPTY** |
| Route wiring / DI | `src/application/config.py` | `configure_routes` was `...`; **no DI/composition root** |
| App entrypoint | `main.py` vs `src/application/app.py` | **duplicated**; Dockerfile ran health-only `main:app` |
| DTOs | `src/adapters/rest/v1/DTOs/*` | exist; Pydantic-v1 `class Config` (inconsistent w/ v2 domain) |
| Config/settings | — | **MISSING** (no pydantic-settings; k8s injects `SECRET_KEY`, app never reads it) |
| Alembic / migrations | — | **MISSING** |
| docker-compose + Cockroach | — | **MISSING** |
| Tests | — | **MISSING** |
| k8s manifests | `infra/k8s/manifests` | present; Kong-era (→ Envoy later); SA name mismatch; placeholder secret |

---

## Bugs & security issues found

1. **Wrong app runs.** Dockerfile CMD `main:app` serves health-only `main.py`; real `create_application` never used.
2. **Writes never persist.** `get_session` yields; repo only `flush()`es; nothing `commit()`s.
3. **Cockroach driver missing.** `cockroachdb+asyncpg://…` needs `sqlalchemy-cockroachdb`, absent from deps. See [ADR-0005](adr/0005-cockroachdb-sqlalchemy-alembic.md).
4. **Argon2 misconfigured.** `rounds=18`→`time_cost=18`, far above OWASP; no memory/parallelism. See [ADR-0006](adr/0006-argon2id-params.md).
5. **Dead line.** `self.crypt_context.identify` no-op.
6. **Deprecated naive `datetime.utcnow`** in model defaults + repository.
7. **Hardcoded DB URL + unread secret** → pydantic-settings.
8. **Chicken-egg + hash leak** in domain entity → server-set timestamps, never serialize hash.
9. **Error mapping missing** → `ValueError` bubbles to 500; add domain exceptions + handlers.
10. **Uniqueness race** → email-only check; DB `IntegrityError` unmapped.
11. **`is_active` defaults False** → login impossible post-register; Slice A active-on-register, verification deferred.
12. **ServiceAccount mismatch + placeholder secret**; non-blocking (Fase 1 Envoy/Vault).

---

## Slice A — work (per PLANO §12: test-first domain/use-case, test-after adapters)

Hexagonal ports make the unit layer cheap: domain/application are tested against **in-memory
fakes** (no I/O, ms) **test-first** (TDD *here only*). Adapters/infra are **test-after**, on
**real Cockroach via Testcontainers** (no sqlite mock — §12.6). Steps 1–2 are the test-first
unit cycles; Steps 3+ are test-after.

**Step 0 — harness (prereq).**
Dev deps (§12.3 Python): pytest, pytest-asyncio, `httpx.AsyncClient`, testcontainers-python.
`tests/` layout + `conftest.py`. Config scaffolding: `application/settings.py` (pydantic-settings
— DB URL, Argon2 params, JWT keys/TTLs, CORS, env). `domain/exceptions.py`. Ports:
`domain/ports/token_ports.py`, refresh-token domain model.

**Step 1 — fakes (test doubles implementing the ports, via `Protocol`).**
`tests/fakes/`: `InMemoryUserRepository`, `InMemoryRefreshTokenRepository`, `FakeClock`.
State-based, not mocks (classicist). Mock only reserved for true external borders (none in Fase 0).

**Step 2 — unit cycles, test-first (ms, no IO) — the §12.4 Auth focus:**
1. **Password policy** — red: weak→`WeakPasswordError`, strong→ok → green impl.
2. **Hasher** — red: hash≠plain, verify roundtrip, wrong pw→false → green wrap Argon2id (OWASP params).
3. **Token adapter / JWKS** — red: encode/decode roundtrip, expired→`InvalidTokenError`, wrong `typ`→error, bad sig→error, JWKS carries public key → green `adapters/security/jwt_token.py` (EdDSA default / RS256, `kid`, claims `sub/iss/aud/exp/iat/jti/typ`).
4. **register use case** (fake repo) — red: dup email→`UserAlreadyExistsError`, happy→active user + hashed pw → green `application/use_cases/user_use_case.py`.
5. **authenticate** — red: bad pw→`InvalidCredentialsError`, inactive→`InactiveUserError`, happy→token pair → green.
6. **refresh rotation + reuse** — red: happy rotates `jti`; replay a used token→`TokenReuseError` + family revoked → green. *(highest-value cycle; §12.4 names this an Auth focus)* See [ADR-0004](adr/0004-refresh-rotation-reuse-detection.md).

*(PKCE — the third §12.4 Auth unit focus — is Slice B, where the OAuth flow lands.)*

**Step 3 — integration + component, test-after (real Cockroach via Testcontainers):**
First the repo↔Cockroach integration adapter; then the whole service via its API (`httpx.AsyncClient`,
wiring real): `POST /v1/auth/register`→201/409 · `login`→200/401 · `refresh`→rotate + reuse→401 ·
`GET /v1/users/me`→200/401 · `GET /.well-known/jwks.json`→public key. Drives the wiring:
`application/dependencies.py` (composition root + lifespan), routes in `config.py`, collapse
`main.py`/`app.py` to one entrypoint, commit-on-success in `get_session`, `IntegrityError`→conflict,
exception handlers.

**Step 4 — refactor under green:** DTO/mapper cleanup (Pydantic-v2 `ConfigDict`), tz-aware
timestamps, remove dead hasher line, drop hardcoded DB URL.

**Step 5 — local run infra:** add `sqlalchemy-cockroachdb`; `infra/docker/docker-compose.yml`
(Cockroach); Alembic (`alembic.ini` + `migrations/`) with initial `users` + `refresh_tokens`
migration; fix Dockerfile CMD → real app.

**Security & contract lane (§12.4 Auth):**
- **ZAP (DAST)** against the OAuth flow — runs with **Slice B** (flow exists then); **scheduled / pré-release, not per-commit** (§12.6).
- **Pact provider** for `ValidateToken` — **Fase 2** (needs the gRPC contract + Pact Broker).
- SAST / gitleaks / Trivy / Cosign — **CI, Fase 1** (not Fase 0).

**What NOT to test for Auth (§12.4/§12.6):** own E2E UI login (exercised via BFF/component in Fase 1) ·
load tests (not a hot path) · getters/DTO/plumbing · no chasing 100% coverage. Mutation (mutmut) = stretch.

**Pyramid (§12.2):** Unit (majority, fakes, test-first) · Integração (1 adapter ↔ real Cockroach, Testcontainers)
· Componente (service via its API, wiring real) · Contrato (Pact — Fase 2) · E2E/Chaos/Carga: **n/a for Auth in Fase 0**.
**Layout:** `tests/unit/`, `tests/integration/`, `tests/component/`, `tests/fakes/`, `conftest.py`.

## Slice B — rest of Fase 0 (sequenced after A)

> **Status:** audited as **not implemented**; now planned in detail (split B1/B2) in
> [`slice-b-plan.md`](slice-b-plan.md).

Completes PLANO-v2 Fase 0 on top of A: OAuth2 Authorization-Code + PKCE; OIDC discovery
(`/.well-known/openid-configuration`); JWKS `kid` rotation (overlapping keys); password-reset
impl (ports already exist in `password_ports.py`); MFA/TOTP (stretch, §6).

**Beyond Fase 0:** gRPC `ValidateToken` (PLANO §4 Auth row) lands in **Fase 2** with
`shared-protos` + buf — not part of Fase 0.

---

## ADRs — [`docs/auth_service/adr/`](adr/)

Per-service MADR records: [0001 hexagonal](adr/0001-hexagonal-architecture.md) ·
[0002 pydantic domain](adr/0002-pydantic-domain-entity.md) ·
[0003 asymmetric JWT + JWKS](adr/0003-asymmetric-jwt-jwks.md) ·
[0004 refresh rotation + reuse detection](adr/0004-refresh-rotation-reuse-detection.md) ·
[0005 CockroachDB + SQLAlchemy + Alembic](adr/0005-cockroachdb-sqlalchemy-alembic.md) ·
[0006 Argon2id params](adr/0006-argon2id-params.md) ·
[0007 test strategy (applies PLANO §12 to auth)](adr/0007-test-strategy.md).

> PLANO §11 writes `docs/adr/` (flat). We adapt to **per-service** folders for the monorepo;
> other services get their own `docs/<service>/adr/` later.

---

## Alignment with PLANO-v2 §13 Fase 0 (validation trace)

Every Fase 0 deliverable maps to a concrete step here. Nothing in Fase 0 is dropped; the
split is sequencing only.

| PLANO §13 Fase 0 deliverable | Covered by | Slice |
|---|---|---|
| IdP — OAuth2/OIDC + PKCE | OAuth2 code+PKCE, OIDC discovery | B |
| JWKS (+ `kid` rotation) | JWKS endpoint (Step 2.3/3); rotation | A / B |
| refresh (rotation + reuse detection) | Step 2.6 + `refresh_tokens` table | A |
| `register → login → me` (§15) | Steps 2.4–2.5 (use cases) + Step 3 (routes) | A |
| rotas (REST `/v1`) | Step 3 | A |
| use case | Steps 2.4–2.5 | A |
| DI | Step 3 (`application/dependencies.py`) | A |
| Alembic | Step 5 | A |
| **testes** (per §12) | unit test-first (Steps 1–2) + integração/componente on Testcontainers Cockroach (Step 3); ZAP/Pact deferred (B/Fase 2) | A |
| rodando local (docker-compose + Cockroach) | Step 5 | A |
| MFA/TOTP (stretch, §6) | stretch | B |
| gRPC `ValidateToken` (§4 Auth) | **Fase 2** (shared-protos + buf) + Pact provider | — |

Consistent with memory [[overengineered-airbnb-stack]]: IdP próprio (Py, OAuth2/OIDC/JWKS),
CockroachDB OLTP (`auth_db`), Argon2, asymmetric JWT (§6 RS256/EdDSA). Refresh state lives in
Cockroach now (not Redis) — Redis is the BFF's session store in Fase 1, not an auth dependency.

---

## Verification

`pytest` runs throughout (unit **test-first**; integração/componente **test-after** on
Testcontainers Cockroach — §12). The end-to-end check below is the final manual pass once
local infra is up.

1. `docker compose -f services/auth/infra/docker/docker-compose.yml up -d` → Cockroach healthy.
2. `uv run alembic upgrade head` → `users` + `refresh_tokens` created.
3. From `services/auth/`: `uv run uvicorn src.application.app:app` → `/health/ready` ok; `/.well-known/jwks.json` returns public key.
4. `POST /v1/auth/register` → 201; repeat → 409. `login` → access+refresh; verify access JWT vs JWKS. `GET /v1/users/me` + Bearer → 200; bad token → 401.
5. `POST /v1/auth/refresh` rotates; replaying old refresh → revokes family.
6. `uv run pytest` green. `uv run ruff check` clean.
