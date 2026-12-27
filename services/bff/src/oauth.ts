import * as oidc from "openid-client";

import type { Config } from "./config";
import { tracedFetch } from "./telemetry";

/**
 * Thin wrapper over openid-client v6 for the authorization-code + PKCE flow.
 * Discovery is done once at startup; the Configuration is reused per request.
 */
export async function discover(config: Config): Promise<oidc.Configuration> {
  const issuer = new URL(config.issuer);
  const isHttps = issuer.protocol === "https:";
  // Plain-HTTP OIDC sends discovery, the token exchange and the client_secret in
  // cleartext — only ever acceptable for local dev, and it must be opted into
  // EXPLICITLY (BFF_ALLOW_INSECURE). Keying off the URL scheme alone would let a
  // prod misconfig to an http:// issuer silently disable TLS; instead we fail
  // closed and make insecure mode loud.
  if (!isHttps && !config.allowInsecureHttp) {
    throw new Error(
      `refusing insecure issuer ${issuer.origin}: use an https issuer, or set BFF_ALLOW_INSECURE=true for local dev`,
    );
  }
  const insecure = !isHttps && config.allowInsecureHttp;
  if (insecure) {
    console.warn(
      `[bff] INSECURE: plain-HTTP OIDC to ${issuer.origin} (BFF_ALLOW_INSECURE) — local dev only.`,
    );
  }
  const conf = await oidc.discovery(
    issuer,
    config.clientId,
    config.clientSecret,
    undefined,
    {
      // Trace discovery and the token exchange like any other outgoing call.
      [oidc.customFetch]: (url, options) =>
        tracedFetch(url, options as RequestInit),
      execute: insecure ? [oidc.allowInsecureRequests] : [],
    },
  );
  if (insecure) oidc.allowInsecureRequests(conf);
  return conf;
}

export interface AuthRedirect {
  url: string;
  verifier: string;
  state: string;
  nonce: string;
}

/** Build the /authorize redirect with a fresh PKCE challenge, state and nonce. */
export async function buildAuthRedirect(
  conf: oidc.Configuration,
  config: Config,
): Promise<AuthRedirect> {
  const verifier = oidc.randomPKCECodeVerifier();
  const challenge = await oidc.calculatePKCECodeChallenge(verifier);
  const state = oidc.randomState();
  const nonce = oidc.randomNonce();
  const url = oidc
    .buildAuthorizationUrl(conf, {
      redirect_uri: config.redirectUri,
      scope: "openid",
      code_challenge_method: "S256",
      code_challenge: challenge,
      state,
      nonce,
    })
    .toString();
  return { url, verifier, state, nonce };
}

/**
 * Rebuild the callback URL the IdP should see: the configured (public)
 * redirect_uri, carrying forward only the authorization-response query params
 * from the URL the pod actually received.
 *
 * Why: the token exchange's redirect_uri MUST byte-match the one sent to
 * /authorize, or the IdP rejects with invalid_grant ("redirect_uri does not
 * match the authorization code"). openid-client v6 derives that redirect_uri
 * from `currentUrl` (minus query) and offers no public override — but behind a
 * TLS-terminating gateway the pod sees an internal http://<svc>:<port> URL, not
 * the public issuer host the browser used at /authorize. So we hand it a
 * currentUrl whose origin+path is the configured redirect_uri.
 */
export function canonicalCallbackUrl(config: Config, received: URL): URL {
  const canonical = new URL(config.redirectUri);
  canonical.search = received.search;
  return canonical;
}

/** Exchange the code at the callback URL for tokens (verifies PKCE + nonce). */
export async function exchangeCode(
  conf: oidc.Configuration,
  config: Config,
  currentUrl: URL,
  expected: { verifier: string; nonce: string; state: string },
): Promise<{ accessToken: string; refreshToken: string; idToken?: string }> {
  const tokens = await oidc.authorizationCodeGrant(
    conf,
    canonicalCallbackUrl(config, currentUrl),
    {
      pkceCodeVerifier: expected.verifier,
      expectedNonce: expected.nonce,
      expectedState: expected.state,
    },
  );
  return {
    accessToken: tokens.access_token,
    refreshToken: tokens.refresh_token ?? "",
    idToken: tokens.id_token,
  };
}
