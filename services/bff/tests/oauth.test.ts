import { describe, expect, test } from "bun:test";

import type { Config } from "../src/config";
import { canonicalCallbackUrl, discover } from "../src/oauth";

function cfg(over: Partial<Config>): Config {
  return {
    port: 3000,
    issuer: "http://localhost:8000",
    authApiBase: "http://localhost:8000",
    clientId: "bff",
    clientSecret: "x",
    redirectUri: "http://localhost:3000/auth/callback",
    appUrl: "http://localhost:5173",
    appOrigin: "http://localhost:5173",
    redisUrl: "redis://localhost:6379",
    cookieSecure: false,
    allowInsecureHttp: false,
    ...over,
  };
}

describe("canonicalCallbackUrl (token-exchange redirect_uri must match /authorize)", () => {
  const publicUri = "https://auth.airbnb.local:8443/auth/callback";

  // Regression: behind a TLS-terminating gateway the BFF pod receives the
  // callback on its internal http://<svc>:<port> URL. openid-client derives the
  // token-exchange redirect_uri from that inbound URL, so it no longer matches
  // the public redirect_uri sent to /authorize -> IdP returns invalid_grant
  // "redirect_uri does not match the authorization code".
  test("rewrites a pod-internal callback URL to the configured public one", () => {
    const received = new URL(
      "http://bff.microservices:3000/auth/callback?code=abc&state=xyz",
    );
    const canonical = canonicalCallbackUrl(
      cfg({ redirectUri: publicUri }),
      received,
    );
    // origin + path must equal the configured redirect_uri exactly (byte-match
    // is what the IdP compares).
    expect(canonical.origin + canonical.pathname).toBe(
      "https://auth.airbnb.local:8443/auth/callback",
    );
  });

  test("preserves the authorization-response query params", () => {
    const received = new URL(
      "http://10.244.0.7:3000/auth/callback?code=abc&state=xyz",
    );
    const canonical = canonicalCallbackUrl(
      cfg({ redirectUri: publicUri }),
      received,
    );
    expect(canonical.searchParams.get("code")).toBe("abc");
    expect(canonical.searchParams.get("state")).toBe("xyz");
  });

  test("is idempotent when the pod already saw the public URL", () => {
    const received = new URL(`${publicUri}?code=abc&state=xyz`);
    const canonical = canonicalCallbackUrl(
      cfg({ redirectUri: publicUri }),
      received,
    );
    expect(canonical.toString()).toBe(`${publicUri}?code=abc&state=xyz`);
  });
});

describe("discover insecure-issuer gate", () => {
  // Fails closed BEFORE any network call: an http issuer without the explicit
  // opt-in must throw, so a prod misconfig can't silently disable TLS.
  test("rejects an http issuer when BFF_ALLOW_INSECURE is off", async () => {
    await expect(
      discover(
        cfg({ issuer: "http://localhost:8000", allowInsecureHttp: false }),
      ),
    ).rejects.toThrow(/refusing insecure issuer/);
  });
});
