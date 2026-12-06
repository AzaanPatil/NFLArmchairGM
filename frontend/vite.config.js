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
    },
  },
});
