# 0001. Hexagonal architecture (ports & adapters)

- **Status:** Accepted
- **Date:** 2026-12-14
- **Deciders:** project owner

## Context

PLANO-v2 §2/§3 mandates hexagonal architecture per service. The auth_service is the first
service to implement it end-to-end, so it sets the pattern the rest follow. We need business
rules (registration, authentication, token rotation) to be testable without a database or HTTP
server, and infrastructure (Cockroach, JWT lib, FastAPI) to be swappable.

## Decision

We will structure the service as **domain / application / adapters**:

- `domain/` — entities (`models/`) and **ports** (`ports/`, abstract interfaces): `UserRepositoryPort`,
  `PasswordHashingPort`, `PasswordPolicyPort`, `TokenPort`, `RefreshTokenRepositoryPort`, `ClockPort`.
- `application/` — use cases (`UserService`), composition root (`dependencies.py`), settings, app wiring.
- `adapters/` — driven adapters (`persistence/`, `security/`) implementing ports, and driving
  adapters (`rest/`) exposing the app. Dependencies point **inward**; the domain imports nothing
  from adapters.

## Consequences

- The domain/use-case layer is unit-tested against in-memory fakes of the ports — fast, no I/O
  (see [0007](0007-test-strategy.md)).
- Swapping Cockroach, the JWT library, or the web framework touches only an adapter.
- Cost: more indirection and boilerplate (ports + adapters + a composition root) than a flat app.

## Alternatives considered

- **Layered/MVC or a flat FastAPI app** — less ceremony, but couples business rules to the DB and
  framework and makes the learning goal (clean boundaries) impossible to demonstrate.
