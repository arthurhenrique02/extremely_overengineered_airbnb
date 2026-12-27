# 0003 — Event-driven provisioning of SpiceDB tuples

**Status:** Accepted (target architecture). Not yet built — Fase 1 documents the
rule and backfills existing users by hand; the automated path is future work,
for when Kafka is implemented.

**Context:** [PLANO-v2 §6.1](../../PLANO-v2.md), §7 (Kafka), §8 (Outbox/CDC).
Related: [0001](0001-nodeport-edge-for-kind.md), [0002](0002-single-oidc-issuer-across-kind-boundary.md).

## Context

SpiceDB is a pure PDP: a permission exists **only if the relationship tuple
exists**. There is no implicit "a user owns themselves" rule — ReBAC is data,
not convention. The Fase 1 schema is self-ownership only:

```
definition account {
  relation owner: user
  relation admin: user
  permission view = owner + admin
  permission edit = owner + admin
}
```

So `GET /v1/users/{id}` resolves through `account:{id}#view`, which requires a
tuple `account:{id}#owner@user:{id}`. The seed Job wrote exactly one such tuple
(`demo-user-1`). Every real user who registers has **none**, so they are denied
on their own account — the symptom that surfaced this decision (the login loop:
edge-authz denies `/v1/users/me`, the BFF then 500s on the non-JSON denial body).

The question is not a one-off fix. Permissions will multiply: list a house for
rent, book a house, see the home page, admin. Each is owned by a **different
service** and created at a **different moment**. We must decide, once, **who
writes a tuple and when** — in a way that scales past "owns own account".

## Decision

**No domain service writes to SpiceDB directly.** Tuples are provisioned by
events, through the project's existing Outbox → CDC → Kafka backbone:

1. The service that owns the resource writes, **in the same Cockroach
   transaction**, the domain row **and** an outbox event (`auth_service` →
   `user.registered`; later `listing.created`, `booking.confirmed`, …). This
   avoids dual-write (PLANO-v2 §8).
2. **Debezium (CDC)** reads the outbox and publishes to **Kafka** (Strimzi,
   KRaft).
3. A single **tuple-sync consumer** — *not* `auth_service`, *not* the read-only
   `edge-authz` PEP — consumes these events and writes relationships via
   `WriteRelationships` with the **`TOUCH`** operation. One writer for all
   tuples.
4. Delivery is **at-least-once**; the consumer is **idempotent** (dedup on
   `event_id`/`aggregate_id`, and `TOUCH` is create-or-no-op so replay is safe).

For the account itself: `user.registered` → `account:{user_id}#owner@user:{user_id}`.
Because `view` and `edit` both resolve through `owner`, that single tuple grants
the user both view and edit of their own profile. The subject id is the user
**UUID** (the JWT `sub`), never the email — email is not in the SpiceDB model.

**`edge-authz` stays read-only** (`CheckPermission` only). SpiceDB write
credentials live solely with the tuple-sync consumer. Keeping the hot-path PEP
free of write authority is a deliberate blast-radius choice.

### Why `TOUCH` (idempotency)

Two layers make the async path safe:

- **Tuple level:** `TOUCH` creates the tuple or no-ops if it already exists
  (unlike `CREATE`, which errors on a duplicate). Replaying the same event any
  number of times converges to one tuple, no error.
- **Consumer level:** dedup on `event_id`. Even if a message is redelivered,
  `TOUCH` makes reprocessing harmless.

### Failure handling — the user *needs* the permission

A failed ownership write is not a droppable message like a failed notification:
the user is locked out of their own account until it resolves. The outbox makes
the event durable (it cannot be lost), so recovery is a matter of *when*, not
*if*:

1. **Retry / backoff** — most write failures are transient (PDP briefly down).
2. **DLQ as quarantine, not graveyard** — exhausted retries park the message and
   **raise an alert** ("account without owner tuple" is an incident; O11y).
3. **Automated redrive** — replay DLQ messages onto the main topic once SpiceDB
   is healthy; always safe because the write is `TOUCH`.
4. **Reconciliation sweep (backstop)** — a periodic job diffs accounts (Cockroach)
   against owner tuples (SpiceDB) and `TOUCH`es any missing, catching anything
   that escaped even the DLQ.

A small, **monitored** window of "account exists, not yet authorized" is
accepted (the fail-open-and-reconcile choice). It should be short and alarmed
precisely because, for an ownership tuple, the user is broken during it.

## Consequences

- `auth_service` gains no SpiceDB dependency — it emits an event and is done.
  Separation of concerns: the authz boundary owns authz writes.
- One mechanism provisions all tuples; new permission types are "emit an event +
  teach the consumer a mapping", not "wire another service to the PDP".
- Costs: an async window before a new user is authorized, and the DLQ/redrive/
  reconciliation machinery needed to make that window safe.

## Status in Fase 1 (what is actually done now)

- **Nothing above is built.** `auth_service` is synchronous and SpiceDB-unaware.
  No Kafka wiring, no tuple-sync consumer.
- This ADR + [PLANO-v2 §6.1](../../PLANO-v2.md) **document the target**.
- Pre-existing users are covered by a **one-time manual backfill**: an
  idempotent `zed … TOUCH` Job,
  [`shared-infra/k8s/authz/backfill-ownership-job.yaml`](../../../shared-infra/k8s/authz/backfill-ownership-job.yaml),
  run **once**. It is explicitly a migration, **not** part of any workflow.
- Building the event-driven write is tracked as ticket `fase-1/15`.

## Open — to plan when Kafka is implemented

Deferred deliberately; phase to be decided:

- Concrete name and home of the tuple-sync consumer.
- The **DLQ topic** and the **redrive job**.
- Reconciliation-sweep cadence.
- Cross-user view / admin / `follow` permission models (schema additions).
