# Glossary Map

This repo has more than one bounded context. Each has its own glossary; this map says where they
live and how they relate.

## Contexts

- [Authentication / OIDC](./services/auth/GLOSSARY.md): who a user is — the IdP (`services/auth`)
  issues tokens via OAuth2 Authorization-Code + PKCE / OIDC.
- [Authorization / ReBAC](./GLOSSARY.md): what a user may do — SpiceDB (the PDP) and the edge/
  service enforcement points (PEPs).

## Relationships

- **Authentication → Authorization**: the access token's `sub` (a `user` id) *is* the
  **Subject** that the Authorization context checks permissions for. AuthN answers *who*; AuthZ
  answers *what they may do*.
- The **IdP** (Authentication) and the **PDP** (Authorization) are deliberately separate systems
  (defense-in-depth / Zero-Trust, PLANO §6) — never collapsed into one decision point.
