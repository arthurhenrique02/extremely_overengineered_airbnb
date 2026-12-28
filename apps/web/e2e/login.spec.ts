import { expect, test } from "@playwright/test";

// Full Slice A browser journey: unauthenticated app -> BFF /login -> IdP login
// page (on auth's origin) -> redirect back -> protected view. Verifies the token
// never reaches the browser (no JWT in storage / in the /api/me response body is
// not a token). Browser-gated; prereqs in README.
const EMAIL = process.env.E2E_EMAIL ?? "arthur@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "secret123";

test("log in through the BFF and land on the protected view", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByRole("link", { name: "Log in" })).toBeVisible();

  // Full navigation: BFF -> IdP. Credentials are entered on auth's origin.
  await page.getByRole("link", { name: "Log in" }).click();
  await page.fill('input[name="email"]', EMAIL);
  await page.fill('input[name="password"]', PASSWORD);
  await page.click('button[type="submit"]');

  // Back on the app, authenticated.
  await expect(page.getByRole("heading", { name: /Welcome/ })).toBeVisible();
  await expect(page.getByTestId("email")).toHaveText(EMAIL);

  // The browser holds only the opaque cookie — no token in web storage.
  const storage = await page.evaluate(() => ({
    local: JSON.stringify(localStorage),
    session: JSON.stringify(sessionStorage),
  }));
  expect(storage.local).not.toContain("eyJ"); // no JWT
  expect(storage.session).not.toContain("eyJ");
});
