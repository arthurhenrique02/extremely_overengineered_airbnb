# 0003. Asymmetric JWT (EdDSA/RS256) + JWKS

- **Status:** Accepted
- **Date:** 2026-12-14
- **Deciders:** project owner

## Context

PLANO-v2 §6 requires an IdP issuing **asymmetric** JWTs (RS256/EdDSA) with a published **JWKS**
and `kid` rotation. Other services (Listing, etc.) must verify access tokens **without calling
auth** — they fetch the public keys from JWKS. A symmetric secret (HS256) would force sharing the
signing secret with every verifier, which defeats the trust boundary.

## Decision

We will sign tokens with an **asymmetric key**, **EdDSA (Ed25519) by default**, **RS256** as a
configurable fallback (`AUTH_JWT_ALGORITHM`), and publish the public key at
`GET /.well-known/jwks.json`. Implemented in `adapters/security/jwt_token.py` (`JwtTokenAdapter`
behind `TokenPort`) using PyJWT + `cryptography`.

- Tokens carry `sub, iss, aud, iat, exp, jti, typ` (`typ` ∈ {`access`,`refresh`}); the signing
  header includes `kid`.
- Keys are PEM via settings (`AUTH_JWT_PRIVATE_KEY/PUBLIC_KEY`); if empty, an **ephemeral keypair**
  is generated at startup — convenient for dev, replaced by Vault/k8s-mounted keys in prod.
- `decode()` verifies signature/`exp`/`iss`/`aud` and the expected `typ`, raising `InvalidTokenError`.

## Consequences

- Verifiers validate offline via JWKS; the signing key never leaves auth.
- EdDSA keys/signatures are small and fast; RS256 kept for ecosystem compatibility.
- **`kid` rotation (overlapping keys) is Slice B** — Slice A publishes a single static `kid`.
- Ephemeral dev keys mean tokens don't survive a restart in dev (acceptable).

## Alternatives considered

- **HS256 symmetric** — simplest, but requires sharing the secret with every verifier; rejected.
- **Opaque tokens + introspection** — central revocation, but every verify is a network call to
  auth; heavier than JWKS for this learning scope.
