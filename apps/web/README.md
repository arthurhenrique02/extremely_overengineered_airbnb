# web

Thin React + TypeScript client (Vite). Deliberately minimal — it exists as the **browser
origin** for the BFF's cookie/CSRF session and as the **Playwright E2E** target
(PLANO §12.4). It talks **only** to the BFF, never to the IdP or backends directly.

Scope (Fase 1): a login page + one protected page. No design system, no router sprawl.
The auth flow + E2E land in **Slice A / ticket 05** — see
[`docs/fase-1-plan.md`](../../docs/fase-1-plan.md). This commit is the scaffold shell only.

```bash
npm install
npm run dev        # Vite dev server; /api proxied to the BFF (localhost:3000)
npm run test:e2e   # Playwright (added in ticket 05)
```
