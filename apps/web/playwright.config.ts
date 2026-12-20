import { defineConfig } from "@playwright/test";

// Browser-gated E2E — not run in the sandbox (no browser). Needs the full Slice A
// stack: web (vite) + BFF + Redis + auth (IdP) with a seeded user + BFF client.
export default defineConfig({
  testDir: "./e2e",
  use: {
    baseURL: process.env.WEB_BASE ?? "http://localhost:5173",
  },
});
