import { describe, expect, test } from "bun:test";

import type { Config } from "../src/config";
import { discover } from "../src/oauth";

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

describe("discover insecure-issuer gate", () => {
  // Fails closed BEFORE any network call: an http issuer without the explicit
  // opt-in must throw, so a prod misconfig can't silently disable TLS.
  test("rejects an http issuer when BFF_ALLOW_INSECURE is off", async () => {
    await expect(
      discover(cfg({ issuer: "http://localhost:8000", allowInsecureHttp: false })),
    ).rejects.toThrow(/refusing insecure issuer/);
  });
});
