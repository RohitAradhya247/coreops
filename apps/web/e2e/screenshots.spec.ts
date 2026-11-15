import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { COOKIE_NAME, chartsSettled, fakeToken, signIn } from "./support";

/**
 * Screenshots for the phase report. Only runs when SCREENSHOT_DIR is set:
 *   SCREENSHOT_DIR=../../docs/phase-reports/phase-3 pnpm e2e:screenshots   (real marts, locally)
 * CI sets it to a temporary folder and uploads the result as an artifact.
 */
const dir = process.env.SCREENSHOT_DIR;
test.skip(!dir, "SCREENSHOT_DIR not set");

// Charts skip their draw animation under reduced motion, so screenshots show finished charts.
test.beforeEach(async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
});

async function shot(page: Page, name: string) {
  await chartsSettled(page);
  await page.screenshot({ path: path.join(dir!, `${name}.png`), fullPage: true });
}

test("sign-in and session states", async ({ page, context, baseURL }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/login");
  await shot(page, "01-login");
  await context.addCookies([
    { name: COOKIE_NAME, value: fakeToken(Math.floor(Date.now() / 1000) - 60), url: baseURL! },
  ]);
  await page.goto("/sales?from=2017-01-01&to=2017-12-31");
  await expect(page.getByRole("status")).toContainText("Your session ended");
  await shot(page, "07-session-expired");
});

test("dashboards at desktop width (exec)", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await signIn(page, "exec");
  for (const [name, url] of [
    ["02-sales-overview", "/sales"],
    ["03-delivery-performance", "/delivery"],
    ["04-customer-satisfaction", "/satisfaction"],
    ["05-seller-performance", "/sellers"],
  ]) {
    await page.goto(url);
    await shot(page, name);
  }
  await page.goto("/sales?state=SP&category=health_beauty");
  await shot(page, "08-sales-filtered-sp-health-beauty");
  // Entirely past the maturity cut-off: no mature orders, so an empty state, never zeros.
  await page.goto("/satisfaction?from=2018-07-02&to=2018-08-19");
  await shot(page, "10-empty-state");
});

test("403 for support on sales", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await signIn(page, "support");
  const response = await page.goto("/sales");
  expect(response?.status()).toBe(403);
  await shot(page, "06-support-forbidden-sales");
});

test("phone width", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, "analyst");
  await page.goto("/sales");
  await shot(page, "09-phone-sales");
  await page.goto("/delivery");
  await shot(page, "09-phone-delivery");
});
