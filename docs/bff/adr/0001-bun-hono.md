# 0001. BFF runtime + framework: Bun + Hono

- **Status:** Accepted
- **Date:** 2026-12-16
- **Deciders:** project owner

## Context

PLANO-v2 §2/§4 put the web session behind a **BFF (Node/Bun)** acting as a **token-handler**
(§6): it runs OAuth2 Authorization-Code + PKCE against the IdP, keeps access/refresh tokens
server-side in Redis, and hands the browser only an opaque `HttpOnly` cookie. The BFF is
deliberately **thin** — session + upstream proxy + CSRF — not a fat API. §12.3 already lists
`bun test` / `vitest` + MSW as the BFF's test tooling, leaning Bun.

"Node/Bun" and "a framework" were left open. This ADR picks both.

## Decision

We will build the BFF on **Bun** with the **Hono** framework, using **`openid-client`** for the
code+PKCE flow and **`ioredis`** for the server-side token store. The opaque session id lives in
an `HttpOnly + Secure + SameSite` cookie; Redis maps it to the real tokens. CSRF is a
double-submit token plus `Origin`/`Referer` validation.

Hono is chosen because it is built on the **Web-standard `Request`/`Response`** API, runs native
on Bun, is minimal with a fast router, and is TS-first — a good fit for a thin token-handler.

## Consequences

- **Thin + fast.** Hono's minimalism matches a BFF that mostly brokers sessions and proxies;
  Bun gives fast startup and a built-in test runner (`bun test`).
- **Web-standard API.** Portable request/response model; not tied to Node-only internals.
- **Cost: Bun ecosystem is younger than Node's.** If an OIDC/crypto edge case bites under Bun,
  the fallback is Node — and if so, **Fastify** would be the framework (its schema validation +
  plugin maturity only pay off on Node). Revisit via a superseding ADR if that happens.
- The decision is low-risk to reverse: the BFF is small, and Hono/Fastify both expose
  middleware + routing in similar shapes.

## Alternatives considered

- **Node + Fastify** — most mature for large APIs (built-in schema validation, big plugin
  ecosystem), but Node-centric and heavier than a thin BFF needs; keep as the fallback if Bun
  blocks.
- **Node/Bun + Express** — ubiquitous but callback-style, not TS-native, no Web-standard API,
  sleepy maintenance; rejected.
- **Hono on Node** — possible, but then Bun's test runner + speed are lost with little gained.
