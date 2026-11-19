import { expect, test } from "@playwright/test";

import { EXPECTED_PAGES, PATHS, ROLES, chartsSettled, signIn } from "./support";

/** Each role sees exactly its pages, each opens, everything else is a 403. */
for (const role of ROLES) {
  test.describe(`${role}`, () => {
    test("sees only its pages, and each one renders its charts", async ({ page }) => {
      await signIn(page, role);
      const nav = page.getByRole("navigation", { name: "Dashboards" });
      await expect(nav.getByRole("link")).toHaveText(EXPECTED_PAGES[role]);
      // Signing in lands on the first page the role can open.
      // Phase 4.5: every role lands on Overview.
      await expect(page).toHaveURL(/\/overview$/);

      for (const title of EXPECTED_PAGES[role]) {
        const response = await page.goto(PATHS[title]);
        expect(response?.status()).toBe(200);
        await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
        await expect(page.getByLabel("About this data")).toContainText("Data as of");
        await chartsSettled(page);
        expect(await page.locator("[data-chart]").count()).toBeGreaterThan(1);
        // No chart may fail (an empty state is fine on the small fixture data).
        await expect(page.locator("[data-failure]")).toHaveCount(0);
      }
    });

    test("gets a 403 on every page it can't open", async ({ page }) => {
      await signIn(page, role);
      const blocked = Object.keys(PATHS).filter((t) => !EXPECTED_PAGES[role].includes(t));
      for (const title of blocked) {
        const response = await page.goto(PATHS[title]);
        expect(response?.status()).toBe(403);
        await expect(page.getByRole("heading", { level: 1 })).toHaveText(`You can't open ${title}`);
        await expect(page.locator("[data-chart]")).toHaveCount(0);
        for (const allowed of EXPECTED_PAGES[role]) {
          await expect(page.getByRole("main").getByRole("link", { name: allowed })).toBeVisible();
        }
      }
    });
  });
}

test("signing out ends the session", async ({ page }) => {
  await signIn(page, "analyst");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login\?reason=signed_out$/);
  await expect(page.getByRole("status")).toHaveText("You've signed out.");
  await page.goto("/sales");
  await expect(page).toHaveURL(/\/login\?next=%2Fsales$/);
});
