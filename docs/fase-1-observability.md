# Fase 1 — Observability (Slice C)

How the login request becomes **one distributed trace**, browser to database,
and where logs and metrics land. Scope is the Fase 1 acceptance bar — a single
trace waterfall, with logs/metrics wired but lightly asserted. See
[`fase-1-plan.md`](fase-1-plan.md) §Slice C and tickets 09/10.

## The target waterfall

One login request, one trace, these spans in order:

```
browser (SPA)  →  BFF  →  Envoy  →  edge-authz  →  SpiceDB
                                          ↓
                                        auth  →  Cockroach
```

Every hop is a span; W3C `traceparent` carries the trace id across all of them.

## Export topology — everything through Alloy

No service talks to a storage backend directly. Each emitter exports **OTLP** to
the **Alloy** collector, and Alloy fans out:

```
auth / BFF / edge-authz  --OTLP/gRPC-->  ┐
browser SPA              --OTLP/HTTP-->   ├─ Alloy ─┬─ Tempo  (traces)
Envoy                    --OTLP-->        ┘         ├─ Loki   (logs,  ticket 10)
                                                    └─ Mimir  (metrics, ticket 10)
                                                         → Grafana
```

One `OTEL_EXPORTER_OTLP_ENDPOINT` per backend service, pointing at Alloy. The
collector owns batching, routing and backend credentials — services stay
backend-agnostic.

## Browser / SPA tracing (the part that makes the trace start at the browser)

Fase 1 instruments the SPA so the **browser span is the root/parent** of the BFF
span — without it the waterfall would start at the BFF and `browser →` would be
a fiction.

**SDK.** The web app runs `@opentelemetry/sdk-trace-web` with
`@opentelemetry/auto-instrumentations-web` (or at least the `fetch` + XHR
instrumentations). A `WebTracerProvider` with a `BatchSpanProcessor` exports via
the **OTLP/HTTP** exporter — browsers cannot speak OTLP/gRPC, so HTTP is
mandatory here (the backends use gRPC).

**Two things the browser SDK does:**

1. **Emits its own span** for the user action / page load, exported to the
   collector.
2. **Propagates `traceparent`** — the `fetch` instrumentation injects the W3C
   `traceparent` header onto outgoing requests to the BFF (`/api/*`, `/login`,
   …). The BFF's OTel SDK reads it and continues the same trace, so the BFF span
   becomes a **child** of the browser span.

### Plumbing: two distinct network paths

| Path | Direction | CORS needed? | Why |
|---|---|---|---|
| **Span export** | browser → Alloy OTLP/HTTP receiver | **Yes** | The collector is a different origin from the SPA, so the `POST /v1/traces` is cross-origin. An HTTPRoute exposes Alloy's OTLP/HTTP receiver through the gateway (e.g. `https://auth.airbnb.local:8443/v1/traces`), and that endpoint must send CORS headers allowing the SPA origin + the `content-type`/`traceparent` headers. |
| **`traceparent` propagation** | browser → BFF (`/api/*`) | **No** | The SPA and the BFF are served under the **same host** (`auth.airbnb.local:8443`), so these are same-origin requests. No CORS, and the browser is free to set `traceparent`. |

This same-origin property (from [ADR-0002](edge/adr/0002-single-oidc-issuer-across-kind-boundary.md)
— one host for everything) is what keeps the propagation path simple: the only
CORS surface is the OTLP export endpoint.

### Config the SPA needs

- The OTLP/HTTP exporter URL (the gateway `/v1/traces` route), injectable at
  build/runtime — not hardcoded, so it differs between local and any later env.
- `propagateTraceHeaderCorsUrls` is **not** required for the `/api/*` calls
  (same-origin), but the browser SDK must be configured to propagate to the BFF
  origin.

## Envoy span

Envoy Gateway is configured with OTel tracing on the **EnvoyProxy** resource so
the gateway hop emits its own span between the BFF and edge-authz. If this proves
fiddly in kind, the documented fallback is **header-forward-only**: Envoy passes
`traceparent` through untouched (no Envoy span), and the waterfall is
`browser → BFF → edge-authz → …` with the gateway invisible. Prefer the real
span; fall back only if blocked, and note which is in effect.

## Backend propagation

auth, BFF and edge-authz each run their runtime's OTel SDK with the W3C
trace-context propagator (the default). Each reads the inbound `traceparent`,
creates its span as a child, and injects `traceparent` on its outbound calls
(BFF → gateway, edge-authz → SpiceDB, auth → Cockroach). No custom propagation
code — the SDKs' HTTP/gRPC instrumentations handle it.

## Logs + metrics (ticket 10, lightly asserted)

- **Loki**: service logs shipped via Alloy, correlated to traces by `trace_id`
  (the SDK puts the active trace id in the log record).
- **Mimir**: service metrics via Alloy.
- **Beyla** (eBPF): zero-code spans, deployed to contrast with the SDK spans in
  Tempo.
- One minimal Grafana view each confirms logs + metrics flow. No dashboard
  gold-plating in Fase 1.

## Acceptance

Log in once at `https://auth.airbnb.local:8443/`, open Grafana Tempo, find the
request, and see **one** trace rendered as a single waterfall spanning
`browser → BFF → Envoy → edge-authz → SpiceDB → auth → Cockroach`.
