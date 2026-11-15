import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests against a running stack (docs/plans/phase-3.md, section 9).
 *   make up (or the e2e compose override in CI), then: pnpm e2e
 * Screenshots for the phase report: SCREENSHOT_DIR=../../docs/phase-reports/phase-3 pnpm e2e:screenshots
 */
export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: process.env.CI ? 2 : 3,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  outputDir: "test-results",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3001",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
