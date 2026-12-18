# 0010. Auth-hosted static login UI (A2)

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** project owner

## Context

The authorization-code flow redirects the browser to the IdP, where the user authenticates, then
back to the BFF with a `code`. This raises: **where does the login UI live, and who serves it?**

The security of this topology comes from the credential being entered on an **origin the IdP
controls**, isolated from the client SPA (`apps/web`) — *not* from which process renders the HTML.
Three options were weighed:

- **B** — the client SPA (`apps/web`) collects the password and calls auth to mint a code. This
  puts the credential on the *client's* origin: an XSS anywhere in `apps/web` reads the password
  directly. It also reintroduces the ROPC property we removed, and blocks future MFA/passkeys/
  federation (those live at the IdP). Rejected.
- **A1** — auth server-renders the login form (Jinja templates in Python).
- **A2** — a small static login bundle (HTML/TS) built from `services/auth/login-ui/` and served
  **by auth** via FastAPI `StaticFiles`, on auth's own origin.

A1 and A2 are equally secure (same origin boundary); they differ only in who authors/renders the
HTML.

## Decision

We will use **A2**: the login UI is a static HTML/TS bundle under `services/auth/login-ui/`,
built and **served by the auth service** (`StaticFiles`) on auth's origin
(e.g. `https://auth.<host>/authorize`). Python writes no HTML/templates — it serves the static
asset and handles the form `POST` (authenticate → mint `authorization_code` → `302` to
`redirect_uri?code&state`). Credentials are entered on **auth's origin** and never touch
`apps/web`.

## Consequences

- **Security = origin isolation.** The password lives only on auth's origin; an XSS in `apps/web`
  cannot read a credential it never sees. The browser only ever holds the opaque BFF cookie.
- **Future auth methods are IdP-local.** MFA/TOTP, passkeys, and "login with Google" (B2 / §6)
  are added at auth's login UI with **zero** client change.
- **No Python templating**, matching the preference to keep UI as frontend code; and **one
  deployable** (auth static-serves the bundle), not a separate login app.
- **Cost** — a small frontend build step inside `services/auth` (the login bundle), and auth now
  serves static assets. Minor.
- "Login UI in the auth folder **and served by auth**" is what places it on auth's origin —
  moving it into `apps/web` would silently break the security property (collapses to B).

## Alternatives considered

- **B (client-hosted login)** — breaks origin isolation (credential on the client), re-adds ROPC,
  blocks IdP-side auth methods. Rejected.
- **A1 (Python-rendered Jinja)** — equally secure, but puts HTML/templating in the Python service,
  which we'd rather keep as API + static-serving. Rejected in favor of A2's frontend-authored UI.
