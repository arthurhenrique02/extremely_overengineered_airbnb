# 0008. Seeded (static) client registration, not dynamic

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** project owner

## Context

OAuth2 Authorization-Code requires a registered **Client** (`client_id`, `redirect_uris`,
allowed scopes, and — for a confidential client — a secret). Slice B introduces the first client:
the **BFF**. We must decide how clients come to exist: seeded ahead of time, or registered at
runtime via **RFC 7591 Dynamic Client Registration**.

All of this project's clients are **first-party** (BFF now; mobile and Concierge later). Dynamic
registration exists to serve a **third-party developer ecosystem** — a public "build an app on
our API" surface — which this project does not have. Dynamic registration also adds a notable
attack surface (an open `/register` must be gated by initial-access-tokens / software statements,
and is an abuse target).

## Decision

We will register clients **statically**, via a **seeded `clients` table** in Cockroach
(admin-managed), not hardcoded config and not an open registration endpoint. The BFF is seeded as
a **confidential** client requiring **both** PKCE **and** client authentication. Adding a client
later is an admin insert (a migration/seed), not a code change and not self-service.

## Consequences

- **Minimal attack surface** — no runtime registration endpoint to harden or abuse.
- **Data-driven** — a `clients` table (not hardcoded) means new first-party clients are added by
  row, without redeploying code.
- **Cost** — no self-service onboarding. Acceptable: there are no third-party developers to
  onboard. If that ever changes, add RFC 7591 **then**, as a deliberate, separately-secured
  feature (and a good learning exercise) — it layers on top of this table cleanly.
- Confidential-client + PKCE is belt-and-suspenders for the BFF (a server-side client that can
  keep a secret), and PKCE readies us for future public clients (mobile) with no model change.

## Alternatives considered

- **Dynamic client registration (RFC 7591)** — needed only for a third-party ecosystem; large
  attack surface for zero current benefit. Rejected now; revisit only if the API is opened to
  external developers.
- **Hardcoded client config (env/file)** — simplest, but adding a client needs a redeploy and
  mixes client data into configuration. The seeded table is barely more work and cleaner.
