# 0009. id_token: audience separation + nonce

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** project owner

## Context

OIDC (vs plain OAuth2) means the `/token` response also returns a signed **`id_token`** — a JWT
that authenticates the **user to the client**. Delivering it at `/token` is correct and standard:
the token endpoint is back-channel, over TLS, and client-authenticated (this is precisely why the
front-channel **implicit flow**, which returned `id_token` in the URL fragment, is deprecated —
it leaked via history/referrer).

The risks are not in *delivering* `id_token` but in its *use*:

1. **Audience confusion** — an `id_token` is for the client ("who you are"), not an API
   credential. If resource servers accepted `id_token`s, a client could replay one as a Bearer.
2. **Unvalidated tokens** — a client that doesn't verify signature/`iss`/`aud`/`exp`/`nonce` can
   be fed a forged or replayed token.
3. **Leakage to the browser** — in our architecture the **BFF holds tokens server-side**; the
   browser only ever sees an opaque cookie, so this is mitigated by design (§6).

## Decision

We will issue the `id_token` in the `/token` response, and enforce **audience separation** plus
**`nonce` binding**:

- `id_token.aud = client_id`; `access_token.aud = ` the API/resource audience
  (`airbnb-clients`). Resource servers (and `edge-authz`) accept **only** access tokens.
- `id_token` carries `iss`, `sub`, `aud=client_id`, `exp`, `iat`, `nonce` (echoed from the
  `/authorize` request), and `auth_time`.
- Signed with the same asymmetric key/JWKS as access tokens (EdDSA, ADR-0003); the client
  validates it against the published JWKS.

## Consequences

- A token minted for authentication cannot be replayed as an API authorization credential — the
  audiences don't match.
- `nonce` binds the `id_token` to the authorization request that produced it, blocking replay /
  token-injection.
- Verifiers must check `aud` strictly (reject an `id_token` where `aud != client_id`); this is an
  explicit contract, documented here so a future reader doesn't "simplify" the audiences into one.
- The BFF's server-side token custody keeps the `id_token` out of the browser entirely.

## Alternatives considered

- **No `id_token` (plain OAuth2)** — simpler, but then it isn't OIDC and the client has no
  standard, verifiable statement of identity. Rejected: the IdP is meant to be a real OIDC
  provider.
- **One shared audience for id_token + access_token** — removes the separation that prevents
  token confusion; rejected.
- **Implicit flow (id_token via front-channel)** — deprecated, leaks via the URL fragment.
  Rejected; we use authorization-code so the token comes back-channel at `/token`.
