import { defineConfig } from "@playwright/test";

// Declared here so the project needs no Node type package for one value.
declare const process: { env: Record<string, string | undefined> };

const port = process.env.REAL_PORT ?? "8792";
const address = `http://127.0.0.1:${port}`;

/** Runs the built interface on the real server with a new, temporary data folder. */
export default defineConfig({
  testDir: "e2e-real",
  timeout: 25_000,
  workers: 1,
  use: { baseURL: address, browserName: "chromium", permissions: ["clipboard-read", "clipboard-write"], actionTimeout: 6_000 },
  webServer: { command: `python ../scripts/serve_for_tests.py ${port}`, url: `${address}/api/status`, reuseExistingServer: false },
});
