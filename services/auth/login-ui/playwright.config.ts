import { defineConfig } from "@playwright/test";

// Browser-gated E2E — not run in this environment (no browser/Node here).
// AUTH_BASE must point at a running auth service with a seeded user + BFF client.
export default defineConfig({
  testDir: "./e2e",
  use: {
    baseURL: process.env.AUTH_BASE ?? "http://localhost:8000",
  },
});
