# Authorization

> One of two contexts — see [`GLOSSARY-MAP.md`](./GLOSSARY-MAP.md). The other is
> [Authentication / OIDC](./services/auth/GLOSSARY.md).

The ReBAC/Zanzibar vocabulary shared by every service that asks SpiceDB "may this subject do
this?" (the **PDP**) and every point that enforces the answer (a **PEP**). Introduced in Fase 1
with the `user`/`account` model; reused unchanged as domain resources (`listing`, `booking`, …)
arrive in later phases.

## Language

**Subject**:
The identity a permission is checked *for* — always a **user** in this project.
_Avoid_: principal, actor, caller (use in prose, not as the modeled term).

**Resource**:
An object a **Subject** may act on, named `type:id` (e.g. `account:42`). Each resource type is a
SpiceDB `definition`.
_Avoid_: object, entity.

**Relation**:
A named, stored edge from a **Resource** to a **Subject** (e.g. `account:42#owner@user:7`). The
raw fact; permissions are computed from relations.
_Avoid_: role (a relation is finer-grained than a role), grant.

**Permission**:
A computed capability on a **Resource**, derived from **Relation**s via a SpiceDB expression
(e.g. `view = owner + admin`). What a **Check** evaluates.
_Avoid_: scope, privilege.

**Relationship**:
A single stored **Relation** fact — the Zanzibar *tuple* `resource#relation@subject`. SpiceDB's
unit of storage.
_Avoid_: tuple (use **Relationship** as the canonical term), row.

**Check**:
The question "does this **Subject** have this **Permission** on this **Resource**?", answered by
SpiceDB `CheckPermission`. The PDP's core operation.
_Avoid_: lookup, query (reserve for SpiceDB's other APIs).

**PDP** (Policy Decision Point):
The component that *decides* a **Check** — **SpiceDB**. One per system.
_Avoid_: authorizer.

**PEP** (Policy Enforcement Point):
A point that *enforces* a PDP decision by allowing or blocking a request — the Envoy edge (via
`edge-authz`) and, later, each service's own in-domain check. Many per system.
_Avoid_: guard, gatekeeper.

**IdP** (Identity Provider):
The component that establishes *who* a **Subject** is and issues its token — `auth_service`.
Distinct from the **PDP**: the IdP answers *who*, the PDP answers *what they may do*.
_Avoid_: auth server (ambiguous between authN and authZ).
