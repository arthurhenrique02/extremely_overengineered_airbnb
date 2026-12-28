import { describe, expect, test } from "bun:test";
import { issueCsrfToken, originAllowed, tokensMatch } from "../src/csrf";

describe("csrf", () => {
  test("double-submit tokens match only when equal", () => {
    const t = issueCsrfToken();
    expect(tokensMatch(t, t)).toBe(true);
    expect(tokensMatch(t, issueCsrfToken())).toBe(false);
  });

  test("mismatched lengths don't throw and don't match", () => {
    expect(tokensMatch("short", issueCsrfToken())).toBe(false);
  });

  test("origin check accepts the allowed origin (via Origin header)", () => {
    expect(originAllowed("https://app.local", null, "https://app.local")).toBe(
      true,
    );
  });

  test("origin check falls back to Referer's origin", () => {
    expect(
      originAllowed(null, "https://app.local/page", "https://app.local"),
    ).toBe(true);
  });

  test("origin check rejects a foreign origin and missing both", () => {
    expect(originAllowed("https://evil.local", null, "https://app.local")).toBe(
      false,
    );
    expect(originAllowed(null, null, "https://app.local")).toBe(false);
  });
});
