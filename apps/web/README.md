# web

Thin React + TypeScript client (Vite). The **browser origin** for the BFF's
cookie/CSRF session and the **Playwright E2E** target (PLANO §12.4). It talks
**only** to the BFF (`/api/me`, `/login`, `/logout`) — never to the IdP or
backends directly, and never handles a token.

Two states (ticket 05): a **login** entry (`<a href="/login">` → BFF → IdP) and
one **protected** view (`/api/me` → profile + logout). No design system / router.

```bash
npm install
npm run dev          # Vite :5173; /api, /login, /logout, /auth proxied to the BFF (:3000)
npm run test:e2e     # Playwright — browser-gated (needs the full Slice A stack)
```

Verification: the app logic + Playwright E2E are **install/browser-gated** — not
run in the sandbox. The E2E asserts the full login journey and that no JWT lands
in web storage (token stays server-side in the BFF).
