# auth_service — Fase 0 Slice B (OIDC provider): assessment + plan

## Context

Slice A delivered an IdP core: asymmetric JWT + JWKS, `register`/`login`/`refresh`/`me`,
refresh rotation + reuse detection. **Slice B was never implemented** (confirmed by audit
below). Slice B turns that core into a real **OpenID Connect authorization-code provider** — the
thing the **BFF token-handler** (Fase 1 ticket `04`) depends on. Until Slice B lands, the Fase 1
session chain (`04 → 05`, trace `09`) stays blocked.

### Audit — what's missing (confirmed against the code)

| Slice B item | State |
|---|---|
| OAuth2 Authorization-Code + PKCE (`/authorize`, `/token`) | ❌ `login` is a direct password grant (ROPC) |
| OIDC discovery + `id_token` | ❌ only `/.well-known/jwks.json` exists |
| JWKS `kid` rotation (overlapping keys) | ❌ single static `kid="dev-key-1"` |
| Password reset | ❌ ports exist, no use case/route |
| Email verification | ❌ `register` sets `is_active=True` (deferred) |
| MFA/TOTP (stretch) | ❌ absent |

## Decisions (grill results)

- **Split Slice B → B1 + B2.** **B1** (this plan) = the OAuth2/OIDC core that unblocks the BFF:
  authorization-code + PKCE, `/token`, OIDC discovery + `id_token`, a client registry, code
  storage. **B2** (later) = `kid` rotation, password reset, email verification, MFA/TOTP.
- **Client model = a seeded `clients` table** (admin-managed), not hardcoded config and **not**
  dynamic registration (RFC 7591). The BFF is a seeded **confidential** client requiring **both**
  PKCE **and** client authentication. See [ADR-0008](adr/0008-static-client-registration.md).
- **Authorization codes in Cockroach** (`authorization_codes` table), not Redis — codes are
  ephemeral/tiny/TTL'd, and auth stays on Cockroach-only (Redis is the BFF's store). Single-use
  consumption is transactional.
- **OIDC surface = discovery + `id_token`** now; **`/userinfo` deferred** to B2 (the BFF reads
  `/users/me`). `id_token` enforces **audience separation** (`aud=client_id`) + **`nonce`**. See
  [ADR-0009](adr/0009-id-token-audience-nonce.md).
- **Remove the direct `/auth/login` (ROPC)**; the authorization-code flow is the only real path.
  `authenticate_user` stays (the login page uses it). A **test harness drives the full
  `authorize → authenticate → code → token` dance** so coverage doesn't drop (Q5).
- **Login UI = auth-hosted static bundle (A2).** A small HTML/TS login bundle under
  `services/auth/login-ui/`, built and **served by auth via FastAPI `StaticFiles`** on auth's own
  origin. No Python templating; credentials never touch `apps/web`. See
  [ADR-0010](adr/0010-auth-hosted-login-ui.md).

## B1 — work (per PLANO §12: test-first domain/use-case, test-after adapters)

**Step 0 — domain + ports (prereq).**
- Models: `Client` (client_id, hashed secret, redirect_uris, allowed scopes, confidential flag),
  `AuthorizationCode` (code, client_id, user_id, `code_challenge`, `code_challenge_method=S256`,
  redirect_uri, scope, nonce, expires_at, used).
- Ports: `ClientRepositoryPort`, `AuthorizationCodeRepositoryPort`. New settings: issuer URL,
  code TTL, seeded BFF client.

**Step 1 — fakes.** `InMemoryClientRepository`, `InMemoryAuthorizationCodeRepository`
(classicist, via `Protocol`), reuse `FakeClock`.

**Step 2 — unit cycles, test-first (the §12.4 Auth PKCE focus):**
1. **PKCE verify** — red: `S256(code_verifier) != code_challenge → PkceError`; match → ok. Reject
   `plain` method.
2. **Authorization code lifecycle** — red: code is single-use (replay → error + nothing issued),
   TTL-expired → error, redirect_uri/client mismatch → error.
3. **`/authorize` use case** — red: unknown client / bad redirect_uri → error (no redirect);
   valid params + authenticated user → a stored code bound to challenge+nonce.
4. **`/token` exchange** — red: wrong `code_verifier` → error; valid → access + refresh +
   **`id_token`** (claims `iss/sub/aud=client_id/exp/iat/nonce/auth_time`); `aud` separation
   asserted (access `aud=api`, id_token `aud=client_id`).
5. **Discovery document** — unit asserts the advertised endpoints/algs/methods.

**Step 3 — integration + component, test-after (real Cockroach via Testcontainers):**
- Cockroach repos for `clients` + `authorization_codes`; Alembic migration (+ seed BFF client).
- Routes: `GET /authorize` (validate → serve static login bundle), `POST /authorize` (authenticate
  → mint code → 302 to `redirect_uri?code&state`), `POST /token` (exchange), discovery endpoint.
- `StaticFiles` mount serving `login-ui/` build output on auth's origin.
- **Full-flow test harness** (dev/local + component): programmatically drives
  `authorize → POST creds → follow 302 → exchange code+verifier → assert id_token/access`.
- Remove `/auth/login` route + `login()` use-case path + its DTO; migrate/retire its tests.

**Step 4 — refactor under green:** tidy DI wiring, DTOs (Pydantic-v2), error→HTTP mapping for the
new endpoints (OAuth2 error responses: `invalid_grant`, `invalid_client`, `invalid_request`).

**Security lane (§12.4 Auth):** PKCE **S256 required**; **exact** `redirect_uri` match; code
**single-use + short TTL**; **client authentication** for the confidential BFF; **audience
separation** + **nonce** on `id_token`. **ZAP (DAST)** against the `/authorize → /token` flow —
scheduled/pré-release, not per-commit (§12.6).

## B2 — deferred (separate plan/tickets)

`kid` rotation (overlapping keys) · password reset (ports already exist) · email verification
(the `is_active` deferral) · MFA/TOTP (stretch, §6) · OIDC `/userinfo`.

## ADRs

- [0008 — seeded (static) client registration](adr/0008-static-client-registration.md)
- [0009 — `id_token` audience separation + nonce](adr/0009-id-token-audience-nonce.md)
- [0010 — auth-hosted static login UI (A2)](adr/0010-auth-hosted-login-ui.md)

## Alignment / dependency trace

| Need | Covered by | Where |
|---|---|---|
| PLANO §13 Fase 0: OAuth2/OIDC + PKCE | authorization-code + PKCE + discovery + `id_token` | B1 |
| PLANO §6: token never in browser | auth-hosted login (A2) + BFF token-handler | B1 + Fase 1 `04` |
| Fase 1 ticket `04` (BFF code+PKCE) | **this plan is its prerequisite** | B1 |
| JWKS `kid` rotation (§13 Fase 0) | overlapping keys | **B2** |

New terms (Client, Authorization Code, PKCE, `id_token`, scope, nonce) are captured in the
**Authentication/OIDC** glossary context — see [`GLOSSARY-MAP.md`](../../GLOSSARY-MAP.md).
