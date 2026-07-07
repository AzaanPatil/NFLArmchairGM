import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev server on :5173 talks to Django on :8000. CORS_ALLOWED_ORIGINS in
// webapp/settings.py must match this port if you change it.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      // Lets the frontend call fetch("/api/...") without hardcoding the
      // backend origin, and keeps cookies same-site during local dev.
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
      "/accounts": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
});
