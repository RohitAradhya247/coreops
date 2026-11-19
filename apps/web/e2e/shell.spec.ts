import { expect, test, type Page } from "@playwright/test";

import { chartsSettled, signIn } from "./support";

/** The Phase 4.5 shell: the Cmd+K palette and the theme toggle. */

async function openPalette(page: Page) {
  await page.keyboard.press("Control+k");
  const input = page.getByRole("combobox", { name: "Search pages or ask CoreOps" });
  await expect(input).toBeFocused();
  return input;
}

test("Ctrl+K finds a page and Enter opens it, keeping the filters", async ({ page }) => {
  await signIn(page, "analyst");
  await page.goto("/sales?state=SP");
  const input = await openPalette(page);
  await input.fill("deliv");
  await expect(page.getByRole("option").first()).toHaveText(/Delivery performance/);
  await page.keyboard.press("Enter");
  await page.waitForURL(/\/delivery\?state=SP$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Delivery performance");
});

test("arrow keys move the selection and Esc closes, returning focus", async ({ page }) => {
  await signIn(page, "analyst");
  await page.goto("/overview");
  const trigger = page.getByRole("button", { name: "Search pages or ask CoreOps" });
  await trigger.click();
  const input = page.getByRole("combobox", { name: "Search pages or ask CoreOps" });
  await page.keyboard.press("ArrowDown");
  const second = page.getByRole("option").nth(1);
  await expect(second).toHaveAttribute("aria-selected", "true");
  await expect(input).toHaveAttribute("aria-activedescendant", (await second.getAttribute("id"))!);
  await page.keyboard.press("Escape");
  await expect(input).toBeHidden();
  await expect(trigger).toBeFocused();
});

test("a question goes to Ask CoreOps filled in, and is not sent", async ({ page }) => {
  await signIn(page, "analyst");
  await page.goto("/overview");
  const input = await openPalette(page);
  await input.fill("What is the late rate in Bahia?");
  await expect(
    page.getByRole("option", { name: /Ask CoreOps: What is the late rate/ }),
  ).toBeVisible();
  await page.keyboard.press("Enter");
  await page.waitForURL(/\/ask$/);
  const box = page.getByLabel(/Your question|Ask a follow-up/);
  await expect(box).toHaveValue("What is the late rate in Bahia?");
  await expect(box).toBeFocused();
  await expect(page.locator("[data-answer]")).toHaveCount(0);
  expect(page.url()).not.toContain("Bahia");
});

test("support's palette never offers Sales", async ({ page }) => {
  await signIn(page, "support");
  await page.goto("/overview");
  const input = await openPalette(page);
  await input.fill("sales");
  await expect(page.getByRole("option", { name: /Sales overview/ })).toHaveCount(0);
  await input.fill("");
  await expect(page.getByRole("option")).toHaveText([
    /Overview/,
    /Delivery performance/,
    /Customer satisfaction/,
    /Ask CoreOps/,
  ]);
});

async function seriesFill(page: Page): Promise<string | null> {
  return page
    .locator('[data-chart="sales-gmv-trend"] [data-echart] svg path[stroke]')
    .evaluateAll((paths) => {
      const line = paths.find(
        (p) => p.getAttribute("fill") === "none" && p.getAttribute("stroke-width") === "2",
      );
      return line?.getAttribute("stroke") ?? null;
    });
}

test("the theme toggle repaints the page and its charts without a reload, and is kept", async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
  await signIn(page, "exec");
  await page.goto("/sales");
  await chartsSettled(page);
  const before = await seriesFill(page);
  const navigations: string[] = [];
  page.on("framenavigated", (f) => navigations.push(f.url()));

  await page.getByRole("radio", { name: "Dark theme" }).check();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await chartsSettled(page);
  const after = await seriesFill(page);
  expect(before).not.toBeNull();
  expect(after).not.toBe(before);
  expect(navigations).toEqual([]);

  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.getByRole("radio", { name: "System theme" }).check();
  await expect(page.locator("html")).not.toHaveAttribute("data-theme", /./);
});

test("charts follow a system theme change too", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
  await signIn(page, "exec");
  await page.goto("/sales");
  await chartsSettled(page);
  const before = await seriesFill(page);
  await page.emulateMedia({ colorScheme: "dark" });
  await chartsSettled(page);
  await expect.poll(() => seriesFill(page)).not.toBe(before);
});
