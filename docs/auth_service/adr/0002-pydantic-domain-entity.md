# 0002. Pydantic model as the domain entity

- **Status:** Accepted
- **Date:** 2026-12-14
- **Deciders:** project owner

## Context

A purist hexagonal design uses framework-free domain entities (plain dataclasses/`attrs`) with
explicit mappers between domain ↔ persistence ↔ transport. That maximizes isolation but adds
mapper boilerplate. The existing code already modelled `User` as a Pydantic `BaseModel`. We had
to choose between rewriting to pure entities or keeping Pydantic, while fixing two real problems:
the entity carried the hashed password and required `created_at/updated_at` at construction
(a chicken-and-egg at registration).

## Decision

We will **keep Pydantic as the domain entity** (`domain/models/user.py`, `refresh_token.py`,
`token.py`) as a pragmatic trade-off, with guardrails:

- `created_at` / `updated_at` are `Optional`, set by the database on persist.
- The hashed `password` stays on the entity but is **never serialized outward** — the REST layer
  returns a separate `UserResponse` DTO that omits it.
- `model_config = ConfigDict(from_attributes=True)` lets repositories validate straight from ORM rows.

## Consequences

- Less boilerplate; validation and ORM-row parsing come for free.
- Weaker isolation than pure entities: the domain depends on Pydantic. Accepted — Pydantic is
  stable and ubiquitous in the Python lane.
- The "never leak the hash" invariant is enforced by convention + a test asserting no `password`
  field in `UserResponse`; it is not type-enforced.

## Alternatives considered

- **Pure dataclass entities + mappers** — strongest isolation, but mapper code in every direction
  for little practical gain at this scale. Revisit if the domain grows complex.
