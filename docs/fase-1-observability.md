# Fase 1: Observability (Slice C)

How one request becomes **one distributed trace**, from the browser to the
database, and where logs and metrics land. The acceptance bar is that single
trace; logs and metrics are wired but only lightly checked. See
[`fase-1-plan.md`](fase-1-plan.md) §Slice C and tickets 09/10.

## Try it

```powershell
kubectl --context kind-airbnb -n observability port-forward svc/grafana 3001:3000
```

1. Log in at `https://auth.airbnb.local:8443/`.
2. Open `http://localhost:3001/` → Explore → Tempo → TraceQL, and run
   `{resource.service.name="web"}`.
3. Open the most recent trace. "Related logs" shows the log lines of every
   service for that trace.

The dashboard "Fase 1: metrics and logs" has request rates and the log lines
that belong to a trace.

## The trace

```
web (browser)
└─ Envoy                       GET /api/me
   └─ bff
      └─ Envoy                 GET /v1/users/me
         ├─ edge-authz         ext_authz Check
         │  └─ spicedb         CheckPermission
         └─ auth-service
            └─ Cockroach       SELECT
```

Envoy appears twice: the browser reaches the BFF through it, and the BFF calls
auth back through the same gateway.

**Which request is traced end to end?** `GET /api/me`, the call the app makes
right after login. The login steps themselves (`/login`, the login form,
`/auth/callback`) are full-page navigations. A browser cannot attach a
`traceparent` header to those, so each one starts its own trace at Envoy.

## Everything goes through Alloy

No service knows where the data is stored. Each one sends OTLP to the **Alloy**
collector, and only Alloy's config
([`config.alloy`](../shared-infra/observability/config/config.alloy)) names the
backends.

| Sender | How | Data |
|---|---|---|
| browser | OTLP/HTTP, `POST /v1/traces` through the gateway | traces |
| bff, auth-service | OTLP/HTTP, `alloy:4318` | traces, metrics |
| edge-authz | OTLP/gRPC, `alloy:4317` | traces, metrics |
| Envoy, SpiceDB | OTLP/gRPC, `alloy:4317` | traces |
| Beyla | OTLP/HTTP, `alloy:4318` | traces |
| pods in `microservices` | Alloy tails their stdout | logs |

Alloy forwards traces to **Tempo**, logs to **Loki** and metrics to **Mimir**.
**Grafana** reads all three.

Grafana's Drilldown → Traces runs TraceQL metrics queries, which Tempo answers
only with its `metrics_generator` on (`local-blocks` processor in
[`tempo.yaml`](../shared-infra/observability/config/tempo.yaml)). Without it they
fail with `empty ring`, while plain trace search keeps working.

Services export only when `OTEL_EXPORTER_OTLP_ENDPOINT` is set, so local runs
and tests send nothing.

## How each hop is instrumented

- **web**: `@opentelemetry/sdk-trace` with the `fetch` instrumentation
  ([`telemetry.ts`](../apps/web/src/telemetry.ts)). It starts the trace and adds
  `traceparent` to calls to the BFF. There is no XHR instrumentation because the
  app makes no XHR calls. On only in the built app, not in `vite dev`.
- **Envoy**: tracing on the `EnvoyProxy` resource. Its service name in Tempo is
  `edge.microservices`. The planned fallback (forwarding headers without a span)
  was not needed.
- **bff**: hand-written middleware and a `fetch` wrapper
  ([`telemetry.ts`](../services/bff/src/telemetry.ts)). Node's
  auto-instrumentation patches Node's `http` module, which Bun's server and
  `fetch` don't use.
- **edge-authz**: the `otelgrpc` handlers, on the server and on the SpiceDB
  client.
- **auth-service**: FastAPI's built-in telemetry, plus the SQLAlchemy
  instrumentation for the queries.
- **SpiceDB**: its own `--otel-*` flags. They work, but `--help` hides them.

Health probes are not traced.

## The browser's span endpoint

`https://auth.airbnb.local:8443/v1/traces` is the **same origin** as the app, so
it needs no CORS, like everything else behind the gateway
([ADR-0002](edge/adr/0002-single-oidc-issuer-across-kind-boundary.md)). The
route matches that exact path, which beats auth's `/v1` prefix.

The endpoint is **unauthenticated**: a browser cannot keep a secret. Anyone who
can reach the gateway can post fake spans. That is fine in kind; rate-limit it
before exposing it anywhere else.

## Keeping secrets out

`/auth/callback?code=…` carries a live authorization code, so query strings must
never be stored:

- Alloy strips the query from every span before it reaches Tempo. Envoy, for
  one, records the full URL.
- The BFF logs and traces the route only.
- Alloy ships logs from the `microservices` namespace only. Envoy's access log
  contains the full callback URL and lives in another namespace. **Don't add it
  to Loki without redacting it first.**

## Logs and metrics

- bff, edge-authz and auth-service log one JSON object per line, with `trace_id`
  when a request is being handled. In Loki `trace_id` is structured metadata,
  not a label; as a label it would create one stream per request. Query:
  `{app=~".+"} | trace_id="<id>"`.
- Mimir stores OTLP names without the unit suffix:
  `http_server_request_duration_count`, not `…_seconds_count`.

## Beyla next to the SDKs

Beyla watches the same three services from the kernel (eBPF), with no change to
their code. Compare them with `{resource.telemetry.sdk.name="beyla"}`.

- For **edge-authz** its spans land in the same trace as the SDK's.
- For **bff** and **auth-service** they form separate traces.
- It sees the network calls (including the BFF's Redis commands, which the SDK
  setup doesn't cover), but not what happens inside the process.

Its header propagation is off, so it cannot rewrite the SDKs' `traceparent`. It
runs privileged in the host's PID namespace, which is acceptable only in dev.

## Limits

One replica of everything and no persistent volumes: restarting a pod loses its
data. Grafana gives anonymous users admin rights, and is reachable only through
`port-forward`.
