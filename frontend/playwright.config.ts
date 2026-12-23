import { defineConfig } from "@playwright/test";

const address = "http://127.0.0.1:5187";

/** Runs the real interface against the in-memory mock, so no server or data folder is needed. */
export default defineConfig({
  testDir: "e2e",
  timeout: 30_000,
  use: { baseURL: address, browserName: "chromium", permissions: ["clipboard-read", "clipboard-write"] },
  webServer: { command: "npm run dev:mock", url: address, reuseExistingServer: true },
});
