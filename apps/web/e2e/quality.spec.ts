import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { PATHS, chartsSettled, signIn, watchCsp } from "./support";

test("security headers are on every page", async ({ page }) => {
  await signIn(page, "admin");
  for (const path of ["/login", ...Object.values(PATHS)]) {
    const response = await page.goto(path);
    const headers = response!.headers();
    const csp = headers["content-security-policy"];
    expect(csp, path).toContain("default-src 'self'");
    expect(csp).toMatch(/script-src 'self' 'nonce-[^']+' 'strict-dynamic'/);
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).toContain("object-src 'none'");
    expect(headers["x-content-type-options"]).toBe("nosniff");
    expect(headers["referrer-policy"]).toBe("same-origin");
    expect(headers["x-frame-options"]).toBe("DENY");
    expect(headers["cross-origin-opener-policy"]).toBe("same-origin");
    expect(headers["permissions-policy"]).toContain("camera=()");
    expect(headers["cache-control"]).toContain("no-store");
    expect(headers["x-powered-by"]).toBeUndefined();
  }
});

test("no page breaks the content security policy, and none has serious accessibility issues", async ({
  page,
}) => {
  const violations = watchCsp(page);
  await signIn(page, "admin");
  for (const path of Object.values(PATHS)) {
    await page.goto(path);
    await chartsSettled(page);
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    const serious = results.violations.filter(
      (v) => v.impact === "serious" || v.impact === "critical",
    );
    expect(serious.map((v) => `${path}: ${v.id} (${v.nodes.length})`)).toEqual([]);
  }
  await page.goto("/login");
  expect(violations).toEqual([]);
});

test("the sign-in page has no serious accessibility issues", async ({ page }) => {
  await page.goto("/login");
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag22aa"])
    .analyze();
  expect(
    results.violations.filter((v) => v.impact === "serious" || v.impact === "critical"),
  ).toEqual([]);
});

test("keyboard: skip link, navigation and filters", async ({ page }) => {
  await signIn(page, "analyst", "/login?next=%2Fdelivery");
  await page.goto("/delivery");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#main")).toBeFocused();
  // The filter form starts folded at the default filters: Tab to its summary, Enter opens it.
  const summary = page.getByRole("region", { name: "Filters" }).locator("summary");
  for (let i = 0; i < 25 && !(await summary.evaluate((el) => el === document.activeElement)); i++) {
    await page.keyboard.press("Tab");
  }
  await expect(summary).toBeFocused();
  await page.keyboard.press("Enter");
  // Tabbing on reaches the filters and the Apply button; Enter applies them.
  const apply = page.getByRole("button", { name: "Apply filters" });
  const reached: string[] = [];
  for (let i = 0; i < 25 && !(await apply.evaluate((el) => el === document.activeElement)); i++) {
    await page.keyboard.press("Tab");
    reached.push(await page.evaluate(() => document.activeElement?.getAttribute("name") ?? ""));
  }
  expect(reached).toEqual(expect.arrayContaining(["from", "to", "state", "seller_state"]));
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/delivery\?.*from=/);
  // The navigation links are reachable and marked current.
  const current = page
    .getByRole("navigation", { name: "Dashboards" })
    .getByRole("link", { name: "Delivery performance" });
  await expect(current).toHaveAttribute("aria-current", "page");
});

test("phone width: no horizontal scroll, menu opens from the keyboard", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, "exec");
  for (const path of Object.values(PATHS)) {
    await page.goto(path);
    await chartsSettled(page);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    );
    expect(overflow, path).toBeLessThanOrEqual(0);
  }
  const menu = page.getByRole("button", { name: "Open menu" });
  await menu.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("navigation", { name: "Dashboards" })).toBeVisible();
});
