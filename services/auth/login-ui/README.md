# login-ui

The auth service's **own** login page (A2, [ADR-0010](../../../docs/auth_service/adr/0010-auth-hosted-login-ui.md)).
Static HTML/JS served by auth via `StaticFiles` on auth's origin at
`GET /oauth2/authorize` — credentials are entered here, **never** in `apps/web`.
The page carries the OAuth2/OIDC query params into the form POST.

## E2E (browser-gated)

`e2e/login.spec.ts` drives a browser through login → redirect-with-code. It
needs a **running auth stack** with a seeded user + the BFF client, and a
browser — so it does not run in CI-without-browser or in the sandbox.

```bash
npm install
npx playwright install chromium
AUTH_BASE=http://localhost:8000 E2E_EMAIL=... E2E_PASSWORD=... npm run test:e2e
```
