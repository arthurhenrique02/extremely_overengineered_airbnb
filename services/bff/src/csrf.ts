import { randomBytes, timingSafeEqual } from "node:crypto";

import { base64url } from "./pkce";

/** A random double-submit CSRF token (mirrored in a cookie + a header/field). */
export function issueCsrfToken(): string {
  return base64url(randomBytes(32));
}

/** Constant-time equality; safe on mismatched lengths. */
export function tokensMatch(a: string, b: string): boolean {
  const ba = Buffer.from(a);
  const bb = Buffer.from(b);
  if (ba.length !== bb.length) return false;
  return timingSafeEqual(ba, bb);
}

/**
 * The request's origin (from Origin, or the Referer's origin) must equal the
 * app's own origin. Both missing -> reject.
 */
export function originAllowed(
  origin: string | null,
  referer: string | null,
  allowedOrigin: string,
): boolean {
  let candidate = origin;
  if (!candidate && referer) {
    try {
      candidate = new URL(referer).origin;
    } catch {
      candidate = null;
    }
  }
  return candidate === allowedOrigin;
}
