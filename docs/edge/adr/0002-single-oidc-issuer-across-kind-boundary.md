# 0002. A single OIDC issuer host across the kind boundary

- **Status:** Accepted
- **Date:** 2026-12-22
- **Deciders:** project owner

## Context

OIDC requires the issuer URL to be **one identical string** everywhere it
appears: the BFF fetches discovery from it, the browser is redirected to the
`authorization_endpoint` that discovery advertises (built from the issuer), and
the BFF validates `id_token.iss` against it. openid-client rejects a discovery
document whose `issuer` differs from the URL it was fetched from, and rejects an
`id_token` whose `iss` doesn't match.

In kind this is awkward because the issuer URL must resolve from **two** places:

- the **browser**, on the host;
- the **BFF pod**, inside the cluster.

A cluster-internal name (`auth-service.microservices:8000`) isn't reachable from
the browser; a host name (`localhost:8443`) isn't reachable from the pod. Using
different issuer strings on each side breaks discovery or `iss` validation. (We
also hit the related symptom where auth signed the `id_token` with its internal
`jwt_issuer` instead of the public `oidc_issuer` — fixed separately; see auth
[ADR-0009](../../auth_service/adr/0009-id-token-audience-nonce.md).)

## Decision

Use **one external issuer host for the whole in-kind stack:**
`https://auth.airbnb.local:8443` — the edge Gateway's host. It is set identically
on all three participants:

- auth: `AUTH_OIDC_ISSUER=https://auth.airbnb.local:8443` (so discovery +
  `id_token.iss` advertise it),
- BFF: `BFF_ISSUER` = the same,
- browser: hits the same.

It resolves on both sides of the boundary:

- **browser** → `/etc/hosts`: `127.0.0.1 auth.airbnb.local` → kind NodePort → edge,
- **BFF pod** → `hostAliases` mapping `auth.airbnb.local` to the Envoy data-plane
  Service's ClusterIP (the bring-up resolves that IP and patches the Deployment),
  so the pod reaches the issuer by the **same path** the browser does.

Auth registers **both** callback URLs (gateway + `http://localhost:3000/...`) so
the BFF can run either in kind or on the host (decoupled) against the same auth.

## Consequences

- **One issuer, no split-brain.** Discovery, the browser redirect, and
  `id_token.iss` all agree, so openid-client is happy.
- **`hostAliases` is load-bearing and a bit fragile.** It depends on the Envoy
  data-plane Service ClusterIP, which changes if that Service is recreated — the
  bring-up re-resolves and re-patches; re-run that step if the gateway is rebuilt.
- **Dev-only TLS concessions.** The edge serves a self-signed cert, so the BFF
  sets `NODE_TLS_REJECT_UNAUTHORIZED=0` (prod mounts the CA via
  `NODE_EXTRA_CA_CERTS`). `BFF_COOKIE_SECURE=true` since the origin is HTTPS.
- **Decouple stays cheap.** Because both callbacks are registered, moving the BFF
  to the host needs only `.env` changes, not a new auth client.

## Alternatives considered

- **Different issuer URLs inside vs outside** — simplest to wire, but breaks
  discovery/`iss` validation. Rejected.
- **Split-horizon DNS / CoreDNS rewrite** so `auth.airbnb.local` resolves
  in-cluster to auth directly — doable but heavier, and the scheme/port still
  have to line up with the external gateway. `hostAliases` to the gateway is
  lighter and keeps the pod on the exact browser path.
- **MetalLB LoadBalancer IP as the issuer host** — ties the issuer to a dynamic
  LB IP and reintroduces a LB provider (contra [ADR-0001](0001-nodeport-edge-for-kind.md)).
