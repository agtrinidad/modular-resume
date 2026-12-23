import { defineConfig } from "@playwright/test";

// Declared here so the project needs no Node type package for one value.
declare const process: { env: Record<string, string | undefined> };

// Another port lets two checkouts run their tests at the same time.
const port = process.env.MOCK_PORT ?? "5187";
const address = `http://127.0.0.1:${port}`;

/** Runs the real interface against the in-memory mock, so no server or data folder is needed. */
export default defineConfig({
  testDir: "e2e",
  timeout: 30_000,
  use: { baseURL: address, browserName: "chromium", permissions: ["clipboard-read", "clipboard-write"] },
  webServer: { command: `npx vite --mode mock --port ${port} --strictPort`, url: address, reuseExistingServer: true },
});
