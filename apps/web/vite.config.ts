import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The web client never calls backends directly — only the BFF. In dev, proxy
// API calls to the BFF so the browser origin stays single (cookie + CSRF).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": {
        target: "http://localhost:3000",
        changeOrigin: true,
      },
    },
  },
});
