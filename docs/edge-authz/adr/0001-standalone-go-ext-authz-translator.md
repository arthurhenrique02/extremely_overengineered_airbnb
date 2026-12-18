# 0001. Standalone Go ext_authz translator (Envoy → SpiceDB)

- **Status:** Accepted
- **Date:** 2026-12-16
- **Deciders:** project owner

## Context

PLANO-v2 §6 puts **Envoy Gateway as a coarse PEP** at the edge and **SpiceDB as the PDP**
(ReBAC/Zanzibar). Envoy enforces authorization via its **`ext_authz`** filter: before
forwarding a request upstream, Envoy calls an external authorization server and forwards only
on *allow*. That server must implement Envoy's contract — the gRPC service
`envoy.service.auth.v3.Authorization` (or an equivalent HTTP endpoint).

**SpiceDB does not implement Envoy's `ext_authz` contract.** It exposes its *own* gRPC API
(`authzed.api.v1.PermissionsService/CheckPermission`). The two are different protocols with
different request/response shapes. So Envoy cannot call SpiceDB directly — a **translator**
must sit between them: implement what Envoy expects, then call SpiceDB's `CheckPermission`.

This is a property of choosing a **Zanzibar** store: neither SpiceDB nor OpenFGA speaks Envoy
`ext_authz` natively. The components that *do* (OPA via `opa-envoy-plugin`, Topaz) were out of
scope — PLANO §6 explicitly rejects OPA ("sem precisar de OPA"; caveats cover ABAC). So the
translator is an accepted, unavoidable cost of the SpiceDB decision, not an oversight.

The translator runs on **every edge request** — it is a latency-sensitive hot path.

## Decision

We will build **`edge-authz` as a standalone service in Go**. It implements Envoy's
`envoy.service.auth.v3.Authorization` gRPC `ext_authz` contract, and for each request:

1. validates the access JWT using auth's **JWKS** (offline, no call to auth),
2. extracts the **subject** (from `sub`) and the **resource + verb** (from the request path),
3. calls SpiceDB **`CheckPermission`** (gRPC),
4. returns allow / deny to Envoy.

It is its own deployable under `services/edge-authz/`, with its own
`docs/edge-authz/adr/` and CI path trigger. Internal call to SpiceDB is **always gRPC**,
regardless of how Envoy reaches the translator.

## Consequences

- **Clean PEP boundary.** A dedicated service does one job (enforce), reusable by any route at
  the edge. No business service answers authorization questions for resources it doesn't own.
- **Go for the hot path.** Low per-request latency, small static binary, cheap container — it
  runs on every request, so it should be fast and light.
- **Cost: +1 deployable** on the laptop (image, k8s manifest, CI path, its own traces). Accepted
  per the clean-boundary preference over co-locating the check in `auth_service`.
- **Offline JWT validation** via JWKS keeps auth off the request path for verification; only the
  SpiceDB check is a network hop.
- **Low lock-in.** The reusable core is the SpiceDB schema + `CheckPermission` calls; the
  translator is thin wiring. Moving the check in or out of a service later needs no schema change.
- As more resources appear (Fase 2 `listing`, etc.), the path→resource mapping grows here in one
  place rather than scattering across Envoy config.

## Alternatives considered

- **HTTP `ext_authz` route inside `auth_service`** — no new deployable, laptop-friendly; but
  auth would answer authorization for resources it doesn't own (boundary smell), and couples
  edge authz to the auth lifecycle. Rejected in favor of a clean separate service.
- **In-service SpiceDB check only (no edge PEP)** — simplest, but skips the Envoy `ext_authz`
  learning that is the point of this pillar and loses edge defense-in-depth.
- **OPA / Topaz** (speak Envoy `ext_authz` natively, no translator) — would avoid this service,
  but PLANO §6 chose SpiceDB and rejected OPA; adopting OPA just to skip the translator
  contradicts the ReBAC/Zanzibar decision.
- **Envoy Lua / Wasm filter calling SpiceDB** — in-proc, no extra service, but Wasm + gRPC is
  painful and hard to test; rejected.
