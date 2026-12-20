# bff — web token-handler (Bun + Hono)

Fase 1 ticket 04. Owns the web session (PLANO §6, [ADR bun+hono](../../docs/bff/adr/0001-bun-hono.md)):
runs **OAuth2 Authorization-Code + PKCE** against the IdP, keeps access/refresh
tokens **server-side in Redis**, and hands the browser only an opaque
`HttpOnly` cookie. The token never reaches the browser.

## Routes

- `GET /login` → stash PKCE/state/nonce, redirect to the IdP's `/oauth2/authorize`.
- `GET /auth/callback` → exchange the code (verifies PKCE + nonce + state), open a
  server-side session, set the opaque `sid` cookie + a double-submit `csrf` cookie.
- `GET /api/me` → proxy `/v1/users/me` using the server-side access token.
- `POST /logout` → CSRF-checked (double-submit + Origin/Referer); destroy session.

## Verified vs. not

- **`bun test` (runs here, no install):** PKCE S256 (RFC 7636 vector), CSRF
  double-submit + origin check, in-memory session store — the pure logic.
- **Install-gated (`bun install` → hono/openid-client/ioredis):** the route
  wiring (`src/index.ts`), the openid-client flow (`src/oauth.ts`), and the Redis
  adapter (`src/redisSession.ts`) are authored but not executed in the sandbox.
  An MSW-mocked callback→/api/me integration test and deploy into kind come with
  a Redis instance + the seeded BFF client.

```bash
bun install
cp .env.example .env   # set BFF_CLIENT_SECRET to the seeded client's secret
bun test               # pure-logic suite
bun run dev
```
