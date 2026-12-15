# 0004. Refresh-token rotation + reuse detection

- **Status:** Accepted
- **Date:** 2026-12-14
- **Deciders:** project owner

## Context

PLANO-v2 §6/§4 require **refresh rotation + reuse detection** (also a §12.4 Auth test focus).
Long-lived refresh tokens are a theft risk; rotation limits a stolen token's window, and reuse
detection turns a replay into a signal that revokes the whole session lineage.

## Decision

We will model refresh tokens as **rotation families** persisted server-side
(`refresh_tokens` table; `RefreshTokenRepositoryPort`):

- Login opens a **family** (`family_id`) with one token (`jti`).
- Each refresh **rotates**: mark the presented token `used`, issue a successor with a new `jti` in
  the same family.
- Presenting a token that is already `used` (a replay) ⇒ **reuse** ⇒ **revoke the entire family**
  and reject (`TokenReuseError` → 401). Any already-`revoked` token also rejects.
- Expiry is checked against an injected `ClockPort`.

Refresh state lives in **CockroachDB now**, not Redis. Redis is the BFF's session store (Fase 1);
auth does not need it yet, and avoiding it keeps Fase 0's dependency set minimal.

## Consequences

- A stolen+replayed refresh token self-destructs the session family — strong protection.
- The revocation must survive the error response: `SqlAlchemyRefreshTokenRepository.revoke_family`
  **commits itself**, because FastAPI tears down the request session with `GeneratorExit` on the
  raised error, which would otherwise roll the revocation back. This is the one place an adapter
  owns its commit; documented in code.
- Server-side refresh storage means refresh is stateful (a DB row per issued token). Pruning
  expired rows is a later housekeeping job.

## Alternatives considered

- **Stateless refresh (no server record)** — can't detect reuse; rejected.
- **Redis-backed family store** — fine later, but adds a dependency to Fase 0 for no current gain.
