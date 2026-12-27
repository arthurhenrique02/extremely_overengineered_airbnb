# Edge / kind ADRs

Architecture decisions for the north-south **edge** (Envoy Gateway) and how the
stack runs in **local kind**. Cross-cutting: they touch the gateway,
`services/auth`, and `services/bff`.

| ADR | Decision |
|---|---|
| [0001](0001-nodeport-edge-for-kind.md) | NodePort data-plane for the local kind edge — no LoadBalancer. |
| [0002](0002-single-oidc-issuer-across-kind-boundary.md) | One external OIDC issuer host, resolvable by both the browser and the in-cluster BFF. |
| [0003](0003-event-driven-tuple-provisioning.md) | SpiceDB tuples provisioned by events (Outbox→CDC→Kafka→tuple-sync consumer), not by services writing the PDP directly. Documented target; Fase 1 backfills by hand. |

Operational runbook for the gotchas behind these:
[`../../fase-1-kind-troubleshooting.md`](../../fase-1-kind-troubleshooting.md).
Bring-up + topology: [`../../fase-1-kind-bringup.md`](../../fase-1-kind-bringup.md).
