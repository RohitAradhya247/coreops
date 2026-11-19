import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { chartsSettled, signIn } from "./support";

/**
 * Phase 4.5 screenshots, from the production build only:
 *   SCREENSHOT_DIR=../../docs/phase-reports/phase-4.5/checkpoint pnpm exec playwright test e2e/refresh-screenshots.spec.ts
 * SHOTS=checkpoint (default) takes sign-in, Overview and Sales; the final report adds the rest.
 */
const dir = process.env.SCREENSHOT_DIR;
test.skip(!dir, "SCREENSHOT_DIR not set");

const WIDTHS = [
  { name: "1280", width: 1280, height: 900 },
  { name: "360", width: 360, height: 800 },
];
const THEMES = ["light", "dark"] as const;

/**
 * Refuse a development server: its CSP allows inline styles (production's doesn't) and it
 * injects Next's dev overlay. Step 1's screenshots came from the dev server; these can't.
 */
async function assertProduction(page: Page) {
  const response = await page.goto("/login");
  const csp = response!.headers()["content-security-policy"] ?? "";
  // Production: style elements need the nonce. Development: 'unsafe-inline' instead.
  expect(csp, "not a production build").toMatch(/style-src-elem 'self' 'nonce-[^']+'/);
  await expect(page.locator("nextjs-portal")).toHaveCount(0);
}

async function shot(page: Page, name: string) {
  // A page has painted only when its heading is there; signed-in pages also need a panel.
  // (The first support Overview shot was blank: taken before the page had rendered.)
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  if (!name.startsWith("login")) await expect(page.locator("[data-chart]").first()).toBeVisible();
  await chartsSettled(page);
  await expect(page.locator("nextjs-portal")).toHaveCount(0);
  await page.screenshot({ path: path.join(dir!, `${name}.png`), fullPage: true });
}

for (const theme of THEMES) {
  test(`checkpoint: sign-in, Overview and Sales (${theme})`, async ({ page }) => {
    test.setTimeout(180_000);
    await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
    await assertProduction(page);
    for (const w of WIDTHS) {
      await page.setViewportSize({ width: w.width, height: w.height });
      await page.context().clearCookies();
      await page.goto("/login");
      await shot(page, `login-${w.name}-${theme}`);
      await signIn(page, "exec");
      await expect(page).toHaveURL(/\/overview$/);
      await shot(page, `overview-${w.name}-${theme}`);
      await page.goto("/sales");
      await shot(page, `sales-${w.name}-${theme}`);
    }
  });
}

test("checkpoint: support's Overview (light, 1280)", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
  await assertProduction(page);
  await page.setViewportSize({ width: 1280, height: 900 });
  await signIn(page, "support");
  await shot(page, "overview-support-1280-light");
});
