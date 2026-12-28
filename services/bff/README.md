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

## Develop

```bash
bun install
cp .env.example .env   # set BFF_CLIENT_SECRET to the seeded client's secret
bun run lint && bun run typecheck && bun test
bun run dev
```

The tests cover PKCE, CSRF, sessions, the OAuth callback URL and trace
propagation. The openid-client flow and the Redis store are exercised only in
kind. Telemetry is off unless `OTEL_EXPORTER_OTLP_ENDPOINT` is set. See
[`docs/fase-1-observability.md`](../../docs/fase-1-observability.md).
