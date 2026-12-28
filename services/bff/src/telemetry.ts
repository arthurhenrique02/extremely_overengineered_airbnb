import {
  type Attributes,
  SpanKind,
  SpanStatusCode,
  context,
  metrics,
  propagation,
  trace,
} from "@opentelemetry/api";
import { AsyncLocalStorageContextManager } from "@opentelemetry/context-async-hooks";
import { W3CTraceContextPropagator } from "@opentelemetry/core";
import { OTLPMetricExporter } from "@opentelemetry/exporter-metrics-otlp-http";
import { OTLPTraceExporter } from "@opentelemetry/exporter-trace-otlp-http";
import { resourceFromAttributes } from "@opentelemetry/resources";
import {
  MeterProvider,
  PeriodicExportingMetricReader,
} from "@opentelemetry/sdk-metrics";
import {
  BatchSpanProcessor,
  type SpanProcessor,
  TracerProvider,
} from "@opentelemetry/sdk-trace";
import type { MiddlewareHandler } from "hono";

// Hand-written spans rather than Node auto-instrumentation: that works by
// patching Node's http module, which Bun's native server and fetch don't use.

const SCOPE = "bff";
const resource = resourceFromAttributes({
  "service.name": process.env.OTEL_SERVICE_NAME ?? "bff",
});

/** Make spans real and W3C context flow. Until this runs, every span is a no-op. */
export function registerTracing(
  spanProcessors: SpanProcessor[],
): TracerProvider {
  const provider = new TracerProvider({ resource, spanProcessors });
  context.setGlobalContextManager(
    new AsyncLocalStorageContextManager().enable(),
  );
  propagation.setGlobalPropagator(new W3CTraceContextPropagator());
  trace.setGlobalTracerProvider(provider);
  return provider;
}

/** Export to the collector named by OTEL_EXPORTER_OTLP_ENDPOINT; off when unset. */
export function startTelemetry(): void {
  if (!process.env.OTEL_EXPORTER_OTLP_ENDPOINT) return;
  const tracerProvider = registerTracing([
    new BatchSpanProcessor({ exporter: new OTLPTraceExporter() }),
  ]);
  const meterProvider = new MeterProvider({
    resource,
    readers: [
      new PeriodicExportingMetricReader({
        exporter: new OTLPMetricExporter(),
        exportIntervalMillis: 15_000,
      }),
    ],
  });
  metrics.setGlobalMeterProvider(meterProvider);

  // Flush what is still batched when Kubernetes stops the pod.
  process.once("SIGTERM", async () => {
    await Promise.allSettled([
      tracerProvider.shutdown(),
      meterProvider.shutdown(),
    ]);
    process.exit(0);
  });
}

/** One JSON line per event, stamped with the active trace so logs link to traces. */
export function log(
  level: "info" | "error",
  msg: string,
  fields: Attributes = {},
): void {
  const span = trace.getActiveSpan()?.spanContext();
  const line = JSON.stringify({
    time: new Date().toISOString(),
    level,
    msg,
    ...fields,
    ...(span && { trace_id: span.traceId, span_id: span.spanId }),
  });
  if (level === "error") console.error(line);
  else console.log(line);
}

/**
 * Server span, request metric and access log for every request. Only the route
 * is recorded, never the query string: the OAuth callback carries a live
 * authorization code there.
 */
export function observeRequests(): MiddlewareHandler {
  const duration = metrics
    .getMeter(SCOPE)
    .createHistogram("http.server.request.duration", { unit: "s" });

  return async (c, next) => {
    const started = performance.now();
    const parent = propagation.extract(context.active(), c.req.header());
    const method = c.req.method;

    await trace
      .getTracer(SCOPE)
      .startActiveSpan(
        method,
        { kind: SpanKind.SERVER },
        parent,
        async (span) => {
          try {
            await next();
          } finally {
            const attributes = {
              "http.request.method": method,
              "http.route": c.req.routePath,
              "http.response.status_code": c.res.status,
            };
            span.updateName(`${method} ${c.req.routePath}`);
            span.setAttributes(attributes);
            if (c.res.status >= 500)
              span.setStatus({ code: SpanStatusCode.ERROR });

            const seconds = (performance.now() - started) / 1000;
            duration.record(seconds, attributes);
            log("info", "request", { ...attributes, duration_s: seconds });
            span.end();
          }
        },
      );
  };
}

/** `fetch` with a client span, passing the trace on to the callee. */
export async function tracedFetch(
  url: string,
  init?: RequestInit,
): Promise<Response> {
  const { origin, host, pathname } = new URL(url);
  const method = init?.method ?? "GET";

  return trace.getTracer(SCOPE).startActiveSpan(
    `${method} ${pathname}`,
    {
      kind: SpanKind.CLIENT,
      attributes: {
        "http.request.method": method,
        "server.address": host,
        "url.full": origin + pathname,
      },
    },
    async (span) => {
      try {
        const headers = new Headers(init?.headers);
        propagation.inject(context.active(), headers, {
          set: (carrier, key, value) => carrier.set(key, value),
        });
        const res = await fetch(url, { ...init, headers });
        span.setAttribute("http.response.status_code", res.status);
        if (res.status >= 400) span.setStatus({ code: SpanStatusCode.ERROR });
        return res;
      } catch (err) {
        span.recordException(err as Error);
        span.setStatus({ code: SpanStatusCode.ERROR });
        throw err;
      } finally {
        span.end();
      }
    },
  );
}
