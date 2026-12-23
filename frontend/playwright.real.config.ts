import { defineConfig } from "@playwright/test";

const address = "http://127.0.0.1:8792";

/** Runs the built interface on the real server with a new, temporary data folder. */
export default defineConfig({
  testDir: "e2e-real",
  timeout: 25_000,
  workers: 1,
  use: { baseURL: address, browserName: "chromium", permissions: ["clipboard-read", "clipboard-write"], actionTimeout: 6_000 },
  webServer: { command: "python ../scripts/serve_for_tests.py 8792", url: `${address}/api/status`, reuseExistingServer: false },
});
