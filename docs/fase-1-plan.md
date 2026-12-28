# Fase 1 (secure edge + PDP + O11y + CI): plan

## Context

`PLANO-v2.md` §13 Fase 1 delivers: **BFF (token-handler, cookie opaco) · Envoy Gateway na
borda · SpiceDB + modelo inicial · O11y (OTel+Beyla+LGTM) · CI (GH Actions + Trivy/Cosign)**.
Pilar: **sessão segura, PDP/ReBAC, observabilidade, CI**. It sits on top of Fase 0
([`auth_service/fase-0-plan.md`](auth_service/fase-0-plan.md)) — a working IdP.

Unlike Fase 0 (one service), Fase 1 is **cross-service**: it introduces the browser client
(`apps/web`), the session layer (`services/bff`), the edge gateway + its authz translator
(`services/edge-authz`), the authorization store (SpiceDB), the observability stack, and CI.
So this plan lives at the repo-doc root, not under a single service; each **new** service it
spawns gets its own `docs/<service>/adr/` (per the per-service convention, PLANO §11).

**Hard prerequisite — Fase 0 Slice B.** The BFF is a *token-handler*: its reason to exist is
to run **OAuth2 Authorization-Code + PKCE** against the IdP and keep tokens server-side. That
flow (+ OIDC discovery, `/.well-known/openid-configuration`) is **Fase 0 Slice B**, not yet
built. Fase 1 does **not** start until Slice B is green — building the BFF against Slice A's
direct `login` would teach the wrong pattern and be thrown away.

---

## Decisions (grill results)

- **kind is the Fase 1 integration environment.** The whole project runs in Kubernetes;
  Envoy Gateway *is* the Gateway API (k8s-native), and SpiceDB / LGTM / Beyla want a cluster.
  `auth_service` keeps its docker-compose **only** for its own fast local test loop; the Fase 1
  end-to-end demo runs in kind.
- **Prereq gate:** Fase 0 **Slice B (code+PKCE + OIDC discovery)** green *before* Slice A.
- **Slicing:** `Slice 0 → A → B → C` (layout chore → session → authz → observability+CI).
- **Thin frontend in scope.** `apps/web` = React+TS, **login page + one protected page only**,
  no design system, no router sprawl — purely the BFF's browser origin + Playwright E2E target.
- **Repo layout aligned to PLANO §11** (Slice 0): `auth_service/` → `services/auth/`
  (per-service project root), new `apps/web/`, Kong-era manifests dropped (→ Envoy).
- **BFF = Bun + Hono** + `openid-client` (code+PKCE) + `ioredis` (server-side token store).
  Opaque session id in an `HttpOnly + Secure + SameSite` cookie; CSRF double-submit +
  `Origin`/`Referer` check. See [`bff/adr/0001-bun-hono.md`](bff/adr/0001-bun-hono.md).
- **SpiceDB initial model** = `user`/`account` self-ownership + `admin` (no `listing` yet —
  that's Fase 2). Protected route = a user-read gated by `account:{id}#view@user:{caller}`.
- **`edge-authz` = standalone Go service.** It implements Envoy's `ext_authz` gRPC contract and
  translates to SpiceDB's `CheckPermission`. SpiceDB does **not** speak Envoy's contract, so a
  translator is unavoidable; Go for the per-request hot-path latency + static binary. See
  [`edge-authz/adr/0001-standalone-go-ext-authz-translator.md`](edge-authz/adr/0001-standalone-go-ext-authz-translator.md).
- **O11y = full LGTM + Alloy + Beyla + OTel SDK** (auth + BFF + edge-authz), minimal replicas.
  **Acceptance bar is narrow**: one `trace_id` propagated `browser → BFF → Envoy → edge-authz →
  SpiceDB → auth → Cockroach`, visible as a **single trace waterfall** in Tempo/Grafana. Logs
  (Loki) + metrics (Mimir) wired but lightly asserted — no dashboard gold-plating in Fase 1.
- **CI = GH Actions path-based** per project: lint → test → build → **Trivy** scan →
  **Cosign keyless** (GH OIDC, no stored key) → push. **Deploy stays manual `kubectl apply`**;
  ArgoCD/GitOps is Fase 7.

---

## What Fase 1 spawns

| Area | Path | New in Fase 1 |
|---|---|---|
| Frontend | `apps/web/` | thin React+TS (login + 1 protected page) |
| Session | `services/bff/` | Bun+Hono token-handler |
| Edge authz translator | `services/edge-authz/` | Go, Envoy `ext_authz` → SpiceDB |
| Edge gateway | `shared-infra/k8s/gateway/` | Envoy Gateway (Gateway API) — replaces Kong |
| AuthZ store | `shared-infra/k8s/authz/` | SpiceDB + schema + seed tuples |
| Observability | `shared-infra/observability/` | OTel/Beyla/Alloy + Loki/Tempo/Mimir/Grafana |
| CI | `.github/workflows/` | path-based per project |

---

## Slice 0 — repo layout (chore, after Fase 0 Slice B green)

A single mechanical commit, **no logic changes**, so later slices write manifests/CI against
the final paths:

- `auth_service/` → `services/auth/` as its **own project root** (own `pyproject.toml`/uv +
  `src/` layout); the cross-folder `auth_service.` import prefix disappears, tests run from
  inside `services/auth/`.
- Create `apps/web/` scaffold.
- Update references: `fase-0-plan.md` paths, `docker-compose.yml`, Dockerfile CMD,
  `PLANO-v2.md` §15, ADR cross-links.
- Delete Kong manifests (`shared-infra/k8s/kong/`, Kong ingress); reconcile the
  `auth-service-sa` vs `auth-service` ServiceAccount mismatch while here.

---

## Slice A — secure edge + session

Browser logs in through the edge, with the token never reaching the browser.

1. **kind cluster** up + `microservices` namespace; auth deployed into kind (image built in
   Slice 0's layout), Cockroach in-cluster (operator or single-node StatefulSet, few replicas).
2. **Envoy Gateway** (Gateway API: `GatewayClass` + `Gateway` + `HTTPRoute`) terminating TLS,
   routing `/v1/*` → auth. Kong fully retired.
3. **`apps/web`** — React+TS login page + one protected page; talks only to the BFF.
4. **`services/bff`** (Bun+Hono): OAuth2 code+PKCE against the IdP (`openid-client`), stores
   access/refresh in Redis keyed by an opaque session id, sets `HttpOnly+Secure+SameSite`
   cookie, injects the real Bearer on upstream calls, CSRF + `Origin`/`Referer` checks.
5. **Redis** in kind (BFF session store).

**Done (Slice A):** browser → BFF (login via code+PKCE) → cookie set → `GET /v1/users/me`
through Envoy returns the profile; the token is never visible in the browser.

**Tests (per §12.4 BFF row):** `bun test` unit for token-handler/cookie/CSRF; **MSW** for the
upstream IdP; **Playwright** E2E of the login→protected-page flow. No DB tests (BFF owns no data).

---

## Slice B — PDP / ReBAC

One route gated by a real authorization decision at the edge.

1. **SpiceDB** in kind + **initial schema** (see model below) + seed tuples (caller owns own
   `account`).
2. **`services/edge-authz`** (Go): implements `envoy.service.auth.v3.Authorization`
   (gRPC ext_authz); validates the access JWT via auth's JWKS, extracts subject + resource
   from the path, calls SpiceDB `CheckPermission`, returns allow/deny.
3. **Envoy `ext_authz` filter** → `edge-authz`; the user-read route now requires a SpiceDB
   allow.

Initial SpiceDB schema (`shared-infra/k8s/authz/schema.zed`):

```zed
definition user {}

definition account {
  relation owner: user
  relation admin: user
  permission view = owner + admin
  permission edit = owner + admin
}
```

Protected route = `GET /v1/users/{id}` → `account:{id}#view@user:{caller}`. (Resource-level
ReBAC on domain objects like `listing` lands in Fase 2, reusing exactly this vocabulary — see
[`../GLOSSARY.md`](../GLOSSARY.md).)

**Done (Slice B):** a request for *your own* account passes; a request for someone else's is
`403` at the edge, before auth is ever hit.

**Tests:** `go test` unit for the translator (JWT→subject, path→resource, allow/deny mapping)
with a **fake SpiceDB client**; integration via Testcontainers SpiceDB (spike-then-stabilize —
§12.1, new tech). Envoy wiring validated by a component-level request through the gateway.

---

## Slice C — observability + CI

Instrument and gate the real traffic from A/B. Design + browser-OTel wiring:
[`fase-1-observability.md`](fase-1-observability.md).

1. **OTel SDK** in the **browser/SPA** (OTLP/HTTP, `traceparent` parent of the BFF span) and
   in auth, BFF, edge-authz; **W3C `traceparent`** propagated across every hop. Envoy emits
   its own span (fallback: header-forward-only).
2. **Beyla** (eBPF, zero-code spans) deployed to contrast with the SDK spans.
3. **Alloy** collector → **Loki** (logs) / **Tempo** (traces) / **Mimir** (metrics) →
   **Grafana**. Minimal replicas.
4. **CI** (`.github/workflows/`), path-based per project (`services/auth/**`, `services/bff/**`,
   `services/edge-authz/**`, `apps/web/**`): lint (ruff / biome / golangci-lint) → test
   (pytest / bun test / go test) → build image → **Trivy** scan → **Cosign keyless sign**
   (GH OIDC) → push. Deploy stays manual.

**Done (Slice C):** the `GET /api/me` call right after login is a **single trace waterfall**
(`browser → Envoy → BFF → Envoy → edge-authz → SpiceDB → auth → Cockroach`) visible in Grafana Tempo; CI green on PR for each
changed project, images scanned + signed in the registry.

---

## Verification (end-to-end, in kind)

1. `kind create cluster` + apply `shared-infra/k8s` (namespaces, gateway, SpiceDB, Redis,
   Cockroach, observability) → all healthy.
2. Open `apps/web` → login → redirected through BFF's code+PKCE → protected page renders; the
   browser holds **only** an opaque cookie (verify: no JWT in storage/network to the browser).
3. `GET` own account via the protected route → `200`; `GET` another account → `403` at the edge.
4. In Grafana Tempo: find the `GET /api/me` call after login → one trace spanning
   browser→Envoy→BFF→Envoy→edge-authz→SpiceDB→auth→Cockroach.
5. CI: a PR touching `services/bff/**` runs only BFF lint/test/build/scan/sign; image appears
   signed in the registry (`cosign verify`).

---

## ADRs

- [`bff/adr/0001-bun-hono.md`](bff/adr/0001-bun-hono.md) — BFF runtime + framework.
- [`edge-authz/adr/0001-standalone-go-ext-authz-translator.md`](edge-authz/adr/0001-standalone-go-ext-authz-translator.md)
  — why a standalone Go translator (and why SpiceDB can't be Envoy's ext_authz directly).

Likely further ADRs as slices land: Envoy Gateway vs retired Kong (§15); Cosign keyless signing;
SpiceDB consistency model (zookies) when tuples start syncing via events (Fase 3).

---

## Alignment with PLANO-v2 §13 Fase 1 (validation trace)

| PLANO §13 Fase 1 deliverable | Covered by | Slice |
|---|---|---|
| BFF (token-handler, cookie opaco) | `services/bff` (Bun+Hono, Redis, opaque cookie) | A |
| Envoy Gateway na borda | `shared-infra/k8s/gateway` (Gateway API), Kong retired | A |
| SpiceDB + modelo inicial | SpiceDB + `user`/`account` schema + seed tuples | B |
| (PEP at edge) | `services/edge-authz` + Envoy `ext_authz` filter | B |
| O11y (OTel + Beyla + LGTM) | OTel SDK + Beyla + Alloy → Loki/Tempo/Mimir/Grafana | C |
| CI (GH Actions + Trivy/Cosign) | path-based pipeline, Trivy scan, Cosign keyless | C |

Enabling work not named in §13 but required: **Slice 0** repo-layout alignment, **`apps/web`**
(browser origin for the BFF), **Fase 0 Slice B** as the prerequisite OAuth flow.
Istio ambient (mTLS) stays **Fase 2**; ArgoCD/Vault/OpenTofu stay **Fase 7**.
