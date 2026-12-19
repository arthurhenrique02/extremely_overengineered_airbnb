import * as oidc from "openid-client";

import type { Config } from "./config";

/**
 * Thin wrapper over openid-client v6 for the authorization-code + PKCE flow.
 * Discovery is done once at startup; the Configuration is reused per request.
 */
export async function discover(config: Config): Promise<oidc.Configuration> {
  return oidc.discovery(
    new URL(config.issuer),
    config.clientId,
    config.clientSecret,
  );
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

/** Exchange the code at the callback URL for tokens (verifies PKCE + nonce). */
export async function exchangeCode(
  conf: oidc.Configuration,
  currentUrl: URL,
  expected: { verifier: string; nonce: string; state: string },
): Promise<{ accessToken: string; refreshToken: string; idToken?: string }> {
  const tokens = await oidc.authorizationCodeGrant(conf, currentUrl, {
    pkceCodeVerifier: expected.verifier,
    expectedNonce: expected.nonce,
    expectedState: expected.state,
  });
  return {
    accessToken: tokens.access_token,
    refreshToken: tokens.refresh_token ?? "",
    idToken: tokens.id_token,
  };
}
