import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The web client never calls backends directly — only the BFF. In dev, proxy the
// BFF's paths to it so the browser origin stays single (cookie + CSRF). The login
// redirect chain (/login -> IdP -> /auth/callback -> back here) flows through here.
const bff = "http://localhost:3000";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": { target: bff, changeOrigin: true },
      "/login": { target: bff, changeOrigin: true },
      "/logout": { target: bff, changeOrigin: true },
      "/auth": { target: bff, changeOrigin: true },
    },
  },
});
