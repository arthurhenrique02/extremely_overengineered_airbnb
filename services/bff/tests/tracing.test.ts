import {
  afterAll,
  beforeAll,
  beforeEach,
  describe,
  expect,
  test,
} from "bun:test";
import { SpanKind } from "@opentelemetry/api";
import {
  InMemorySpanExporter,
  SimpleSpanProcessor,
} from "@opentelemetry/sdk-trace";
import * as oidc from "openid-client";

import { createApp } from "../src/app";
import type { Config } from "../src/config";
import { InMemorySessionStore } from "../src/session";
import { registerTracing } from "../src/telemetry";

// Seam: the BFF's HTTP edge. A fake upstream stands in for the gateway and
// records the headers it receives, so we observe propagation from outside.
const TRACE_ID = "0af7651916cd43dd8448eb211c80319c";
const BROWSER_SPAN_ID = "b7ad6b7169203331";
const traceparent = `00-${TRACE_ID}-${BROWSER_SPAN_ID}-01`;

const exporter = new InMemorySpanExporter();
let upstream: ReturnType<typeof Bun.serve>;
let upstreamTraceparent: string | null;
let app: ReturnType<typeof createApp>;
let cookie: string;

beforeAll(async () => {
  registerTracing([new SimpleSpanProcessor({ exporter })]);
  upstream = Bun.serve({
    port: 0,
    fetch(req) {
      upstreamTraceparent = req.headers.get("traceparent");
      return Response.json({ email: "a@example.com", username: "a" });
    },
  });
  const base = `http://localhost:${upstream.port}`;
  const config: Config = {
    port: 0,
    issuer: base,
    authApiBase: base,
    clientId: "bff",
    clientSecret: "x",
    redirectUri: "http://localhost:3000/auth/callback",
    appUrl: "http://localhost:5173",
    appOrigin: "http://localhost:5173",
    redisUrl: "",
    cookieSecure: false,
    allowInsecureHttp: true,
  };
  const store = new InMemorySessionStore();
  const sid = await store.createSession({
    accessToken: "t",
    refreshToken: "r",
  });
  cookie = `sid=${sid}`;
  const conf = new oidc.Configuration({ issuer: base }, "bff", "x");
  app = createApp({ config, conf, store });
});

afterAll(() => upstream.stop(true));

beforeEach(() => {
  exporter.reset();
  upstreamTraceparent = null;
});

describe("trace propagation", () => {
  test("continues the browser's trace and carries it to the upstream call", async () => {
    const res = await app.request("/api/me", {
      headers: { cookie, traceparent },
    });
    expect(res.status).toBe(200);

    const spans = exporter.getFinishedSpans();
    const server = spans.find((s) => s.kind === SpanKind.SERVER);
    const client = spans.find((s) => s.kind === SpanKind.CLIENT);

    expect(server?.spanContext().traceId).toBe(TRACE_ID);
    expect(server?.parentSpanContext?.spanId).toBe(BROWSER_SPAN_ID);
    expect(client?.parentSpanContext?.spanId).toBe(
      server?.spanContext().spanId,
    );
    expect(upstreamTraceparent).toBe(
      `00-${TRACE_ID}-${client?.spanContext().spanId}-01`,
    );
  });

  test("never records the authorization code from the callback URL", async () => {
    await app.request("/auth/callback?code=SECRET-CODE&state=nope", {
      headers: { traceparent },
    });
    const spans = exporter.getFinishedSpans();
    expect(spans.length).toBe(1);
    expect(
      JSON.stringify(spans.map((s) => [s.name, s.attributes])),
    ).not.toContain("SECRET-CODE");
  });
});
