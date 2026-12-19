# Authentication / OIDC

The vocabulary of the IdP (`services/auth`): establishing *who* a user is and issuing tokens via
OAuth2 Authorization-Code + PKCE / OpenID Connect. The `sub` of the tokens issued here is the
**Subject** of the [Authorization](../../GLOSSARY.md) context.

## Language

**Client**:
An application registered with the IdP to start an auth flow, identified by a `client_id` with
allowed `redirect_uris` and scopes. The BFF is a **confidential Client**. Clients are seeded, not
self-registered.
_Avoid_: app, consumer, relying party (use **Client**).

**Authorization Code**:
A short-lived, single-use value the IdP hands the **Client** after the user authenticates, which
the Client exchanges at the token endpoint for tokens. Bound to a **PKCE** challenge, a
`redirect_uri`, and a **Client**.
_Avoid_: auth code, grant code, ticket.

**PKCE**:
Proof Key for Code Exchange: the Client sends a hashed `code_challenge` (method `S256`) at
authorize time and the matching `code_verifier` at token time, proving the same party that
started the flow is finishing it.
_Avoid_: code challenge (that's one field of PKCE, not the whole mechanism).

**Access token**:
The credential a Client presents to call APIs; audience (`aud`) = the API/resource. Verified
offline against the **JWKS**.
_Avoid_: bearer, API token.

**id_token**:
A signed OIDC token that authenticates the user **to the Client** (`aud = client_id`), carrying
`nonce` and `auth_time`. **Not** an API credential — distinct audience from the **Access token**.
_Avoid_: identity token, user token.

**Refresh token**:
A longer-lived token a Client exchanges for a new **Access token**; rotated on each use with
reuse detection (ADR-0004).
_Avoid_: renewal token.

**Scope**:
A space-delimited set of permissions a **Client** requests for its tokens (e.g. `openid`).
_Avoid_: permission (reserve that for the Authorization context), claim.

**Nonce**:
A value the Client puts in the authorize request and verifies echoed in the **id_token**, binding
the token to that request to block replay.
_Avoid_: state (that's the Client's redirect-CSRF value, not echoed into the id_token).
