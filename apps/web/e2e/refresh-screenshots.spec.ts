import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { COOKIE_NAME, chartsSettled, fakeToken, signIn } from "./support";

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
  // A page has painted only when its heading is there; dashboards also need a panel.
  // (The first support Overview shot was blank: taken before the page had rendered.)
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  if (!/^(login|ask|doc|forbidden|empty)/.test(name)) {
    await expect(page.locator("[data-chart]").first()).toBeVisible();
  }
  await chartsSettled(page);
  await expect(page.locator("nextjs-portal")).toHaveCount(0);
  await page.screenshot({ path: path.join(dir!, `${name}.png`), fullPage: true });
}

for (const theme of THEMES) {
  test(`checkpoint: sign-in, Overview and Sales (${theme})`, async ({ page }) => {
    test.skip(process.env.SHOTS === "final", "final set only");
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
  test.skip(process.env.SHOTS === "final", "final set only");
  await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
  await assertProduction(page);
  await page.setViewportSize({ width: 1280, height: 900 });
  await signIn(page, "support");
  await shot(page, "overview-support-1280-light");
});

/**
 * The final report's "after" set (SHOTS=final): every page at 1280 and 360 in both themes, and
 * the 403, empty and session-expired states at 1280. There is no chart-error shot: nothing on
 * the real marts makes a chart fail without faking a failure, and the error states are covered
 * by component tests (dashboard.test.tsx).
 */
const FINAL_PAGES = [
  ["overview", "/overview"],
  ["sales", "/sales"],
  ["delivery", "/delivery"],
  ["satisfaction", "/satisfaction"],
  ["sellers", "/sellers"],
  ["ask", "/ask"],
  ["doc", "/docs/refund-policy"],
] as const;

for (const theme of THEMES) {
  test(`final: every page and state (${theme})`, async ({ page, context, baseURL }) => {
    test.skip(process.env.SHOTS !== "final", "SHOTS=final not set");
    test.setTimeout(300_000);
    await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
    await assertProduction(page);
    for (const w of WIDTHS) {
      await page.setViewportSize({ width: w.width, height: w.height });
      await context.clearCookies();
      await page.goto("/login");
      await shot(page, `login-${w.name}-${theme}`);
      await signIn(page, "exec");
      for (const [name, url] of FINAL_PAGES) {
        await page.goto(url);
        await shot(page, `${name}-${w.name}-${theme}`);
      }
    }
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto("/sales?state=SP&category=health_beauty");
    await shot(page, `sales-filtered-1280-${theme}`);
    // Entirely past the maturity cut-off: no mature orders, so an empty state, never zeros.
    await page.goto("/satisfaction?from=2018-07-02&to=2018-08-19");
    await shot(page, `empty-state-1280-${theme}`);
    await context.clearCookies();
    await signIn(page, "support");
    const forbidden = await page.goto("/sales");
    expect(forbidden?.status()).toBe(403);
    await shot(page, `forbidden-1280-${theme}`);
    await context.clearCookies();
    await context.addCookies([
      { name: COOKIE_NAME, value: fakeToken(Math.floor(Date.now() / 1000) - 60), url: baseURL! },
    ]);
    await page.goto("/sales?from=2017-01-01&to=2017-12-31");
    await expect(page.getByRole("status")).toContainText("Your session ended");
    await shot(page, `login-session-expired-1280-${theme}`);
  });
}
