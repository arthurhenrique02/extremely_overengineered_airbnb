import { describe, expect, test } from "bun:test";
import { challengeFor, createPkcePair } from "../src/pkce";

// RFC 7636 Appendix B worked example — independent source of truth.
const RFC_VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk";
const RFC_CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM";

describe("pkce", () => {
  test("challengeFor matches the RFC 7636 vector", () => {
    expect(challengeFor(RFC_VERIFIER)).toBe(RFC_CHALLENGE);
  });

  test("createPkcePair is S256 and self-consistent", () => {
    const { verifier, challenge, method } = createPkcePair();
    expect(method).toBe("S256");
    expect(challengeFor(verifier)).toBe(challenge);
  });

  test("values are base64url (no +, /, or = padding)", () => {
    const { verifier, challenge } = createPkcePair();
    for (const v of [verifier, challenge]) {
      expect(v).not.toContain("+");
      expect(v).not.toContain("/");
      expect(v).not.toContain("=");
    }
  });
});
