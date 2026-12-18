# Architecture Decision Records — edge-authz

Per-service ADRs for the `edge-authz` service (Envoy `ext_authz` → SpiceDB translator / edge
PEP). Format is lightweight [MADR](https://adr.github.io/madr/); see
[../../auth_service/adr/0000-template.md](../../auth_service/adr/0000-template.md).

Lifecycle: `Proposed → Accepted → (Superseded by NNNN)`. Never edit an accepted ADR's
decision; supersede it with a new one.

| # | Title | Status |
|---|-------|--------|
| [0001](0001-standalone-go-ext-authz-translator.md) | Standalone Go ext_authz translator (Envoy → SpiceDB) | Accepted |

Context: [../../fase-1-plan.md](../../fase-1-plan.md).
