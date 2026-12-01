import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the dashboard calls /api on the same address; Vite forwards it to the backend.
// In production the same is done by nginx (Docker) or by the backend itself (FRONTEND_DIST).
export default defineConfig({
  // The GitHub Pages build is served from /<repo>/; PAGES_BASE is set by .github/workflows/pages.yml.
  base: process.env.PAGES_BASE ?? "/",
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": "http://localhost:8000" } },
  test: { environment: "node" },
});
