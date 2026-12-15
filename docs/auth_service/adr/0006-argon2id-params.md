# 0006. Argon2id password hashing parameters

- **Status:** Accepted
- **Date:** 2026-12-14
- **Deciders:** project owner

## Context

PLANO-v2 §6 mandates Argon2 for password hashing. The existing adapter passed `rounds=18` as
Argon2's `time_cost` (far above OWASP guidance, making every hash painfully slow) and set no
memory or parallelism. It also had a dead no-op line (`crypt_context.identify`).

## Decision

We will hash with **Argon2id** (the `pwdlib` default type) using OWASP-aligned, **settings-driven**
parameters (`adapters/persistence/password_hasher.py`, behind `PasswordHashingPort`):

| Parameter | Default (`AUTH_ARGON2_*`) | Note |
|---|---|---|
| `time_cost` | 2 | iterations |
| `memory_cost` | 65536 KiB (64 MiB) | OWASP floor is 19 MiB; 64 MiB chosen for margin |
| `parallelism` | 1 | |

Params are injectable so constrained laptops / fast test runs can lower them
(tests use `time_cost=1, memory_cost=8192`). The dead line is removed.

## Consequences

- Hashing cost is sane and tunable without code changes.
- Changing params later doesn't invalidate existing hashes (Argon2 encodes params in the hash
  string); a `check_needs_rehash`-on-login upgrade path can be added when params change.

## Alternatives considered

- **bcrypt** — solid but older; Argon2id is the current OWASP first choice and the PLANO decision.
- **Keeping `time_cost=18`** — ~10× too slow; a login-latency and DoS-amplification footgun.
