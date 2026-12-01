import { readFileSync } from "node:fs";
import path from "node:path";

import { expect, type Page } from "@playwright/test";

export type Role = "exec" | "analyst" | "support" | "admin";
export const ROLES: Role[] = ["exec", "analyst", "support", "admin"];

export const API_URL = process.env.E2E_API_URL ?? "http://localhost:8001";
/** SESSION_COOKIE_SECURE=false locally and in the e2e stack, so no __Host- prefix. */
export const COOKIE_NAME = process.env.E2E_COOKIE_NAME ?? "coreops_session";

/** The repo's .env, for local runs; CI passes the values in the environment. */
function dotenv(): Record<string, string> {
  try {
    const text = readFileSync(path.resolve(__dirname, "../../../.env"), "utf8");
    return Object.fromEntries(
      text
        .split("\n")
        .filter((l) => /^[A-Z0-9_]+=/.test(l))
        .map((l) => [l.slice(0, l.indexOf("=")), l.slice(l.indexOf("=") + 1)]),
    );
  } catch {
    return {};
  }
}

const fileEnv = dotenv();

export function password(role: Role): string {
  const name = `DEMO_${role.toUpperCase()}_PASSWORD`;
  const value = process.env[name] ?? fileEnv[name];
  if (!value) throw new Error(`${name} is not set (environment or .env)`);
  return value;
}

export const email = (role: Role) => `${role}@coreops.example`;

/** Which dashboards each role should see, in nav order (the API's permission map). */
export const EXPECTED_PAGES: Record<Role, string[]> = {
  exec: ["Sales overview", "Delivery performance", "Customer satisfaction", "Seller performance"],
  analyst: [
    "Sales overview",
    "Delivery performance",
    "Customer satisfaction",
    "Seller performance",
  ],
  admin: ["Sales overview", "Delivery performance", "Customer satisfaction", "Seller performance"],
  support: ["Delivery performance", "Customer satisfaction"],
};

export const PATHS: Record<string, string> = {
  "Sales overview": "/sales",
  "Delivery performance": "/delivery",
  "Customer satisfaction": "/satisfaction",
  "Seller performance": "/sellers",
};

export async function signIn(page: Page, role: Role, start = "/login"): Promise<void> {
  await page.goto(start);
  await page.getByLabel("Email").fill(email(role));
  await page.getByLabel("Password").fill(password(role));
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"));
}

/**
 * Wait until every chart on the page has rendered or shown a state: no skeletons left, every
 * ECharts figure reports data-chart-ready="true" (set on ECharts' "finished" event), and every
 * figure's SVG has drawn marks. Fails naming the chart, so a screenshot can't catch a blank one
 * (Phase 4.5 step 1 did: blank dark charts on Delivery).
 */
export async function chartsSettled(page: Page): Promise<void> {
  await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
  await expect(page.locator('[data-echart][data-chart-ready="false"]')).toHaveCount(0);
  const blank = await page.evaluate(() =>
    [...document.querySelectorAll<HTMLElement>("[data-echart]")]
      .filter((figure) => {
        // Marks: filled shapes that aren't the transparent background. Axes and grid are strokes.
        const marks = [...figure.querySelectorAll("svg path, svg rect")].filter((el) => {
          const fill = el.getAttribute("fill");
          return (
            fill && fill !== "none" && fill !== "transparent" && !/^rgba?\(.*,\s*0\)$/.test(fill)
          );
        });
        // One is enough: a filtered bar chart can have a single bar. A blank chart has none.
        return marks.length === 0;
      })
      .map((figure) => figure.closest("[data-chart]")?.getAttribute("data-chart") ?? "unknown"),
  );
  expect(blank, `charts with no drawn marks: ${blank.join(", ")}`).toEqual([]);
}

/** A JWT-shaped token with the given exp; the signature is garbage, so the API refuses it. */
export function fakeToken(exp: number): string {
  const encode = (value: object) => Buffer.from(JSON.stringify(value)).toString("base64url");
  return `${encode({ alg: "HS256", typ: "JWT" })}.${encode({ sub: "x", role: "exec", exp })}.bad-signature`;
}

/** Collects CSP violations reported to the console. */
export function watchCsp(page: Page): string[] {
  const violations: string[] = [];
  page.on("console", (message) => {
    if (/Content Security Policy|Refused to/i.test(message.text())) violations.push(message.text());
  });
  return violations;
}

/**
 * Open the filter form (Phase 4.5 folds it into a disclosure that starts closed when every
 * filter is at its default). Does nothing if it's already open.
 */
export async function openFilters(page: Page): Promise<void> {
  const details = page.getByRole("region", { name: "Filters" }).locator("details");
  if (!(await details.evaluate((d) => (d as HTMLDetailsElement).open))) {
    await details.locator("summary").click();
  }
}
