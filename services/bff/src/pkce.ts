import { createHash, randomBytes } from "node:crypto";

/** base64url without padding (RFC 7636 / RFC 4648 §5). */
export function base64url(buf: Buffer): string {
  return buf
    .toString("base64")
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
}

/** S256 challenge for a verifier: BASE64URL(SHA256(verifier)). */
export function challengeFor(verifier: string): string {
  return base64url(createHash("sha256").update(verifier).digest());
}

export interface PkcePair {
  verifier: string;
  challenge: string;
  method: "S256";
}

/** A fresh PKCE pair for one authorization request. */
export function createPkcePair(): PkcePair {
  const verifier = base64url(randomBytes(32));
  return { verifier, challenge: challengeFor(verifier), method: "S256" };
}
