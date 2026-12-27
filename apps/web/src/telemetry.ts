import { context, propagation, trace } from "@opentelemetry/api";
import { W3CTraceContextPropagator } from "@opentelemetry/core";
import { OTLPTraceExporter } from "@opentelemetry/exporter-trace-otlp-http";
import { registerInstrumentations } from "@opentelemetry/instrumentation";
import { FetchInstrumentation } from "@opentelemetry/instrumentation-fetch";
import { resourceFromAttributes } from "@opentelemetry/resources";
import {
  BatchSpanProcessor,
  StackContextManager,
  TracerProvider,
} from "@opentelemetry/sdk-trace";

/**
 * Start a trace at every fetch and pass it on (`traceparent`), so the browser
 * is the root of the waterfall. Spans go to /v1/traces on this same origin,
 * which the edge Gateway routes to the collector. Login itself is full-page
 * navigation, which cannot carry a `traceparent`.
 */
export function startTracing(): void {
  const url = new URL("/v1/traces", window.location.origin).href;

  // Without a context manager no span is ever active, and no header is sent.
  context.setGlobalContextManager(new StackContextManager().enable());
  trace.setGlobalTracerProvider(
    new TracerProvider({
      resource: resourceFromAttributes({ "service.name": "web" }),
      spanProcessors: [
        new BatchSpanProcessor({ exporter: new OTLPTraceExporter({ url }) }),
      ],
    }),
  );
  propagation.setGlobalPropagator(new W3CTraceContextPropagator());
  registerInstrumentations({
    instrumentations: [new FetchInstrumentation({ ignoreUrls: [url] })],
  });
}
