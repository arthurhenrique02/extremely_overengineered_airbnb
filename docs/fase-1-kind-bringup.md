# Fase 1 — full stack in kind (opt A), and how to decouple

This is the **everything-in-kind** bring-up: Cockroach, auth, Envoy Gateway,
SpiceDB, edge-authz, the client tier (Redis + BFF + web) and the observability
stack all run in one local kind cluster behind a single edge origin. It matches `fase-1-plan.md`'s
end-to-end demo. It is also built to **decouple**: one flag drops the client tier
so you run BFF/web on the host for a fast loop.

> **Status: deploy-gated.** These manifests and scripts are authored but have not
> been run in a cluster from this repo's CI/sandbox (no docker/kind here). Treat
> the "First-run checklist" below as the list of things to confirm the first time
> you bring it up on a real machine.

## Topology — one origin

Everything the browser touches goes through the edge Gateway at
`https://auth.airbnb.local:8443`. One origin means the BFF's cookie + CSRF just
work, and there is no dev-server proxy.

```
                         https://auth.airbnb.local:8443  (Envoy Gateway, TLS)
browser ───────────────────────────┬───────────────────────────────────────
                                    │  path-prefix routing (longest wins)
   /                → web (nginx static SPA)
   /api /login /logout /auth        → bff        (token-handler; tokens server-side)
   /v1/users/{id}   → auth   [ext_authz: edge-authz → SpiceDB CheckPermission]
   /v1/traces       → alloy  (the browser's spans; see fase-1-observability.md)
   /v1 /oauth2 /.well-known /login-ui /health → auth (public: login, discovery, JWKS)

bff ──(code+PKCE, server-side tokens)──> auth        bff ──> redis (session store)
edge-authz ──> spicedb (PDP)      edge-authz ──(verify JWT via JWKS)──> auth
auth ──> cockroachdb
```

## Run it

```bash
# Full stack in kind (opt A):
./shared-infra/scripts/kind-up.sh                 # bash
./shared-infra/scripts/kind-up.ps1                # PowerShell

# One-time host entry so the issuer host resolves in the browser:
#   127.0.0.1  auth.airbnb.local
# Then open https://auth.airbnb.local:8443/ and accept the self-signed cert.
```

The script is ordered and idempotent: cluster → namespace/RBAC → Cockroach →
auth → Envoy Gateway (helm) → TLS → observability → gateway+routes → SpiceDB+seed → edge-authz +
ext_authz → Redis + BFF + web → point BFF at the gateway → verify.

Restarting pods by hand has two side effects:

- **SpiceDB** keeps everything in memory. After a restart, delete and re-apply
  `schema-seed-job.yaml`, then `backfill-ownership-job.yaml`, or every request is
  denied.
- **auth** generates a new signing key on each start. Restart edge-authz after
  it (edge-authz loads the key once, at startup), then log in again.

## The one hard part: a single OIDC issuer across the kind boundary

OIDC requires the issuer URL to be **the same string everywhere** — the BFF
fetches discovery from it, the browser is redirected to the `authorization_endpoint`
inside it, and the BFF validates `id_token.iss` against it. In kind that URL has
to resolve from **two** places:

| Who | How `auth.airbnb.local` resolves |
|---|---|
| browser (host) | `/etc/hosts`: `127.0.0.1 auth.airbnb.local` → kind NodePort → gateway |
| BFF (in-cluster pod) | `hostAliases` → the Envoy data-plane Service ClusterIP |

So all three are set to the **same** value, the external gateway host:

- auth: `AUTH_OIDC_ISSUER=https://auth.airbnb.local:8443` (configmap `oidc_issuer`)
- BFF: `BFF_ISSUER` = same (bff-config)
- browser: hits the same host

The script resolves the Envoy data-plane Service ClusterIP and patches the BFF
Deployment's `hostAliases` so the in-pod lookup of `auth.airbnb.local` reaches the
gateway (the same path the browser takes). Without this, discovery returns a
browser-unreachable endpoint, or `id_token.iss` fails to match.

Two dev-only concessions on this path, both flagged in the manifests:
- **`NODE_TLS_REJECT_UNAUTHORIZED=0`** on the BFF — Node won't trust the
  self-signed edge cert. Prod mounts the CA via `NODE_EXTRA_CA_CERTS` instead.
- **`BFF_COOKIE_SECURE=true`** — correct now that the origin is HTTPS.

## Decouple — run BFF/web locally

One flag keeps the in-cluster infra (gateway, auth, SpiceDB, edge-authz) but
drops Redis + BFF + web and their routes:

```bash
./shared-infra/scripts/kind-up.sh --client-local
./shared-infra/scripts/kind-up.ps1 -ClientLocal
```

Then run BFF + web on the host. auth already registers **both** callback URLs
(`bff_redirect_uris` has the gateway one *and* `http://localhost:3000/auth/callback`),
so a host BFF works against the same kind auth. Local BFF `.env`:

```bash
BFF_ISSUER=https://auth.airbnb.local:8443        # same single issuer
BFF_AUTH_API_BASE=https://auth.airbnb.local:8443
BFF_REDIRECT_URI=http://localhost:3000/auth/callback   # the host BFF's own port
BFF_APP_URL=http://localhost:5173
BFF_APP_ORIGIN=http://localhost:5173
BFF_REDIS_URL=redis://localhost:6379             # your own local Redis
BFF_COOKIE_SECURE=false
NODE_TLS_REJECT_UNAUTHORIZED=0                    # self-signed edge cert
```

Why decoupling is clean: each tier is its own directory
(`shared-infra/k8s/redis`, `services/bff/infra/k8s`, `apps/web/infra/k8s`) and its
own route file, so skipping it is "don't apply these files" — which is exactly
what the flag does. The single-issuer design means a host BFF talks to the same
auth with no reconfiguration beyond its `.env`.

> A third mode exists and is unchanged by any of this: **pure-local, no kind** —
> `web (vite) → bff (host) → auth (docker-compose / port-forward)` with
> `oidc_issuer=http://localhost:8000`. That path uses local `.env` files, not
> these manifests.

## First-run checklist (verify on a real cluster)

1. `kubectl get pods -n microservices` — all Running (cockroach, auth, spicedb,
   edge-authz; + redis, bff, web unless `--client-local`).
2. `kubectl get gateway,httproute,securitypolicy -n microservices` — `edge`
   Programmed; routes Accepted; `users-extauthz` Accepted.
3. Host entry `127.0.0.1 auth.airbnb.local` added; browser trusts (or accepts)
   the self-signed cert.
4. `https://auth.airbnb.local:8443/` → the web app loads; "Log in" → auth's
   hosted login → back to the protected view; **no JWT in browser storage**.
5. Protected route: own account `GET /v1/users/{me}` → 200; another id → **403 at
   the edge** (check `kubectl logs deploy/edge-authz` shows the deny, and auth is
   never hit).
6. `services/edge-authz/go.sum` exists (the script runs `go mod tidy` if not);
   `edge-authz:dev`, `bff:dev`, `web:dev` images loaded into kind.

Most-likely first-run snags: the self-signed cert (browser + Node trust), the
`hostAliases` IP (re-run the patch if the gateway Service was recreated), and the
seed `demo-user-1` id not matching a real auth user — update the seed
relationship (`shared-infra/k8s/authz/schema-seed-job.yaml`) to your user's uuid
for the full user-read demo.

## Tear down

```bash
kind delete cluster --name airbnb
```

## See also

- [`fase-1-kind-troubleshooting.md`](fase-1-kind-troubleshooting.md) — symptom →
  cause → fix for the gotchas (no-LB/NodePort, kube-context trap, `redirect_uri
  not registered`, OIDC issuer, in-cluster reachability).
- [`edge/adr/0001-nodeport-edge-for-kind.md`](edge/adr/0001-nodeport-edge-for-kind.md)
  — why NodePort, not a LoadBalancer.
- [`edge/adr/0002-single-oidc-issuer-across-kind-boundary.md`](edge/adr/0002-single-oidc-issuer-across-kind-boundary.md)
  — the single-issuer-host design.
