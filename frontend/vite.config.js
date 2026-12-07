import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Dev server on :5173 talks to Django on :8001 (not :8000 -- that port
// is taken by an unrelated project's server on this machine; run this
// project's backend with `py manage.py runserver 8001`).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      // Lets the frontend call fetch("/api/...") without hardcoding the
      // backend origin, and keeps cookies same-site during local dev.
      "/api": {
        target: "http://127.0.0.1:8001",
        changeOrigin: true,
      },
      "/accounts": {
        target: "http://127.0.0.1:8001",
        changeOrigin: true,
      },
      // Django admin (and its CSS) on the same origin, so signing in at
      // /admin/login/ also signs you into the site -- the local way in
      // while Google/Apple keys aren't set up (Phase 13.6 admin test).
      "/admin": {
        target: "http://127.0.0.1:8001",
        changeOrigin: true,
      },
      "/static": {
        target: "http://127.0.0.1:8001",
        changeOrigin: true,
      },
      // Phase 14.1 site pages served by Django.
      "^/(privacy|terms|healthz)/": {
        target: "http://127.0.0.1:8001",
        changeOrigin: true,
      },
    },
  },
});
