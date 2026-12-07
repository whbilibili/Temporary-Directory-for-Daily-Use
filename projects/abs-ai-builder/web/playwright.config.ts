import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/e2e",
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:38101",
    browserName: "chromium",
    channel: process.env.ABS_PLAYWRIGHT_USE_CHROME ? "chrome" : undefined,
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: "cd ../backend && uv run --locked python tests/serve_offline.py",
      url: "http://127.0.0.1:38102/api/v1/healthz",
      timeout: 60_000,
    },
    {
      command: "npm run dev -- --webpack --hostname 127.0.0.1 --port 38101",
      url: "http://127.0.0.1:38101",
      env: { ABS_BACKEND_ORIGIN: "http://127.0.0.1:38102", NEXT_TELEMETRY_DISABLED: "1" },
      timeout: 60_000,
    },
  ],
});
