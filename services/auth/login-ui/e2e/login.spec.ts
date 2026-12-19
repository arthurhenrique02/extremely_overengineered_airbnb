import { expect, test } from "@playwright/test";

// Drives the auth-hosted login page (A2) through to the redirect-with-code.
// Prereqs (see README): a running auth stack with a seeded user + BFF client.
// RFC 7636 §B PKCE pair.
const CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM";
const REDIRECT = "https://bff.local/callback";

const EMAIL = process.env.E2E_EMAIL ?? "arthur@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "secret123";

test("login on auth's page redirects back with an authorization code", async ({
  page,
}) => {
  // Don't actually load the external callback — capture the redirect URL.
  await page.route(`${REDIRECT}**`, (route) =>
    route.fulfill({ status: 200, body: "ok" }),
  );

  const params = new URLSearchParams({
    client_id: "bff",
    redirect_uri: REDIRECT,
    response_type: "code",
    scope: "openid",
    state: "xyz",
    code_challenge: CHALLENGE,
    code_challenge_method: "S256",
    nonce: "n-1",
  });
  await page.goto(`/oauth2/authorize?${params}`);

  // Credentials are entered on auth's origin (not apps/web).
  await page.fill('input[name="email"]', EMAIL);
  await page.fill('input[name="password"]', PASSWORD);
  await page.click('button[type="submit"]');

  await page.waitForURL(`${REDIRECT}**`);
  const url = new URL(page.url());
  expect(url.searchParams.get("code")).toBeTruthy();
  expect(url.searchParams.get("state")).toBe("xyz");
});
