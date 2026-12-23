import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  build: { outDir: "../backend/modular_resume/web", emptyOutDir: true },
  server: {
    host: "127.0.0.1",
    port: 5173,
    // The mock API reads the sample fixture, which sits outside this folder.
    fs: { allow: [".."] },
    // The API refuses foreign origins, so the dev proxy presents itself as local.
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8765",
        changeOrigin: true,
        headers: { origin: "http://127.0.0.1:8765" },
      },
    },
  },
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}"], setupFiles: ["src/test-setup.ts"] },
});
