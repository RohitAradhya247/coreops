import { expect, test } from "@playwright/test";

import { chartsSettled, signIn, type Role } from "./support";

/**
 * Overview makes about 11 API calls per view. Phase 4.5's checkpoint found that a few
 * browsers loading it at once exhausted the API's connection pool (audit writes timed out,
 * pages showed errors). Six sessions, every role, open Overview at the same moment.
 */
const SESSIONS: Role[] = ["exec", "analyst", "support", "admin", "exec", "analyst"];

test("Overview loads for several sessions at once, with no failed chart", async ({ browser }) => {
  test.setTimeout(120_000);
  const contexts = await Promise.all(SESSIONS.map(() => browser.newContext()));
  const pages = await Promise.all(contexts.map((c) => c.newPage()));
  // Sign in one after another (the login rate limit is per address), then load together.
  for (const [i, page] of pages.entries()) await signIn(page, SESSIONS[i]);
  const responses = await Promise.all(pages.map((page) => page.goto("/overview")));
  for (const [i, response] of responses.entries()) {
    expect(response?.status(), `${SESSIONS[i]} session ${i}`).toBe(200);
  }
  await Promise.all(
    pages.map(async (page, i) => {
      await chartsSettled(page);
      await expect(page.locator("[data-failure]"), `${SESSIONS[i]} session ${i}`).toHaveCount(0);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText("Overview");
    }),
  );
  await Promise.all(contexts.map((c) => c.close()));
});
