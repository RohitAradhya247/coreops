import { expect, test, type Page } from "@playwright/test";

import { chartsSettled, signIn } from "./support";

/**
 * Layout guards (docs/plans/phase-4.5.md, section 6). Phase 4.5 step 1 shipped screenshots
 * where headline figures overlapped at 1280 px; these checks make that a test failure.
 */
const WIDTHS = [1440, 1280, 1024, 768, 360];
const THEMES = ["light", "dark"] as const;
const PAGES = (process.env.LAYOUT_PAGES ?? "/overview,/sales,/delivery,/satisfaction,/sellers")
  .split(",")
  .filter(Boolean);

/** Boxes of every headline figure and its value. */
async function statBoxes(page: Page) {
  return page.locator("[data-stat]").evaluateAll((stats) =>
    stats.map((el) => {
      const value = el.querySelector<HTMLElement>("[data-stat-value]");
      const r = el.getBoundingClientRect();
      return {
        label: el.getAttribute("data-stat") ?? "",
        panel: el.closest("[data-chart]")?.getAttribute("data-chart") ?? "",
        box: { left: r.left, right: r.right, top: r.top, bottom: r.bottom },
        overflow: value ? value.scrollWidth - value.clientWidth : 0,
        valueRight: value ? value.getBoundingClientRect().right : r.right,
        cellRight: r.right,
      };
    }),
  );
}

function intersects(a: { left: number; right: number; top: number; bottom: number }, b: typeof a) {
  // A 0.5 px tolerance for sub-pixel layout.
  return (
    a.left < b.right - 0.5 &&
    b.left < a.right - 0.5 &&
    a.top < b.bottom - 0.5 &&
    b.top < a.bottom - 0.5
  );
}

for (const theme of THEMES) {
  test.describe(`${theme} theme`, () => {
    test.beforeEach(async ({ page }) => {
      await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
      await signIn(page, "exec");
    });

    for (const path of PAGES) {
      test(`${path}: no overlapping or overflowing figures, no sideways scroll, trust marks`, async ({
        page,
      }) => {
        test.setTimeout(120_000);
        for (const width of WIDTHS) {
          await page.setViewportSize({ width, height: 900 });
          await page.goto(path);
          await chartsSettled(page);
          const where = `${path} at ${width}px (${theme})`;

          const stats = await statBoxes(page);
          for (const s of stats) {
            expect(
              s.overflow,
              `${where}: "${s.label}" value overflows its box`,
            ).toBeLessThanOrEqual(0);
            expect(
              s.valueRight,
              `${where}: "${s.label}" value runs past its cell`,
            ).toBeLessThanOrEqual(s.cellRight + 0.5);
          }
          for (let i = 0; i < stats.length; i++) {
            for (let j = i + 1; j < stats.length; j++) {
              expect(
                intersects(stats[i].box, stats[j].box),
                `${where}: "${stats[i].label}" overlaps "${stats[j].label}"`,
              ).toBe(false);
            }
          }

          const sideways = await page.evaluate(
            () => document.documentElement.scrollWidth - window.innerWidth,
          );
          expect(sideways, `${where}: horizontal scroll`).toBeLessThanOrEqual(0);

          // Every page: the data clock. Every panel: "Filters applied" and Source in its footer.
          await expect(page.getByLabel("About this data")).toContainText("Data as of");
          const panels = await page.locator("[data-chart]").evaluateAll((sections) =>
            sections.map((s) => ({
              id: s.getAttribute("data-chart"),
              filters: (s.textContent ?? "").includes("Filters applied:"),
              source: [...s.querySelectorAll("summary")].some((x) => x.textContent === "Source"),
            })),
          );
          expect(panels.length, `${where}: no chart panels`).toBeGreaterThan(0);
          for (const p of panels) {
            expect(p.filters, `${where}: ${p.id} has no "Filters applied"`).toBe(true);
            expect(p.source, `${where}: ${p.id} has no Source`).toBe(true);
          }
        }
      });
    }
  });
}

test("the Sales map panel lists all 27 states, each with a shape, and its classes", async ({
  page,
}) => {
  await signIn(page, "exec");
  await page.goto("/sales");
  await chartsSettled(page);
  const map = page.locator('[data-chart="sales-by-state"]');
  await map.getByText("Show the numbers as a table").click();
  // Every state with sales has a row; the shapes test checks every UF code has an outline.
  await expect(map.locator("tbody tr")).toHaveCount(27);
  await expect(map).toContainText("Shaded by state; area doesn't reflect order volume.");
  // Quintile classes: five, with their edges in the legend.
  await expect(map.getByRole("list", { name: /Colour classes/ }).getByRole("listitem")).toHaveCount(
    5,
  );
});
