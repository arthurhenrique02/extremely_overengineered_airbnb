# 0007. Test strategy (applies PLANO §12 to auth_service)

- **Status:** Accepted
- **Date:** 2026-12-14
- **Deciders:** project owner

## Context

PLANO-v2 §12 defines a repo-wide test strategy: a **pyramid anchored on the hexagon** —
test-first only for domain/use-case (classicist, fakes over ports), test-after for adapters/infra,
spike-then-stabilize for new tech, Pact at boundaries, few E2E. §12.4 gives the Auth-specific
focus. This ADR records how that applies here (it does **not** redefine the strategy — §12 is
authoritative). It also corrects an earlier draft that framed the work as "TDD everywhere".

## Decision

- **Unit (majority), test-first:** domain + application against **in-memory fakes** of the ports
  (`tests/fakes/`: `InMemoryUserRepository`, `InMemoryRefreshTokenRepository`, `FakeClock`). Focus
  per §12.4: **JWKS, refresh rotation + reuse-detection, PKCE** (PKCE in Slice B). No I/O, ms.
- **Integration + component, test-after:** on **real CockroachDB via Testcontainers** (§12.6
  "container > mock de DB" — no sqlite shim). Component exercises the whole app via `httpx.AsyncClient`.
- **Security (DAST):** **OWASP ZAP** against the OAuth flow — lands with Slice B; **scheduled /
  pre-release, not per-commit** (§12.6).
- **Contract:** **Pact provider** for `ValidateToken` — **Fase 2** (needs the gRPC contract + Broker).
- **Not for Auth (§12.4):** own E2E UI login (exercised via BFF/component in Fase 1); load tests
  (not a hot path). Don't chase 100% coverage; don't test DTO/plumbing. Mutation (`mutmut`) = stretch.

Tooling (§12.3 Python): `pytest` + `pytest-asyncio`, `httpx.AsyncClient`, fakes via `Protocol`,
`testcontainers-python`.

## Consequences

- Fast feedback on the hard logic (rotation/reuse) via fakes; real-DB confidence via Testcontainers.
- Integration/component tests need a Docker daemon; they are marked `integration` and can be
  deselected (`-m "not integration"`) for a pure-unit run.
- The reuse-detection commit behavior ([0004](0004-refresh-rotation-reuse-detection.md)) was a bug
  the fakes hid and the Cockroach integration test caught — validating the test-after layer's value.

## Alternatives considered

- **TDD everywhere / aiosqlite for integration** — contradicts §12 (TDD is unit-only; §12.6 forbids
  mocking the DB when a container is cheap). Rejected.
