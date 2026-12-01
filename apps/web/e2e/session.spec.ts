import { expect, test } from "@playwright/test";

import { API_URL, COOKIE_NAME, email, fakeToken, openFilters, password, signIn } from "./support";

test("a wrong password says so, without saying which part was wrong", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill(`nobody-${Date.now()}@coreops.example`);
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toHaveText(
    "Email or password is incorrect.",
  );
  await expect(page).toHaveURL(/\/login/);
});

test("the token stays in an httpOnly cookie the page can't read", async ({ page, context }) => {
  const apiCalls: string[] = [];
  page.on("request", (r) => {
    if (r.url().startsWith(API_URL)) apiCalls.push(r.url());
  });
  await signIn(page, "exec");
  const cookie = (await context.cookies()).find((c) => c.name === COOKIE_NAME);
  expect(cookie).toMatchObject({ httpOnly: true, sameSite: "Lax", path: "/" });
  expect(await page.evaluate(() => document.cookie)).not.toContain(COOKIE_NAME);
  await page.goto("/sales");
  // The browser never talks to the API; the Next.js server does.
  expect(apiCalls).toEqual([]);
});

test("an expired session explains itself and returns to the same view", async ({
  page,
  context,
  baseURL,
}) => {
  await context.addCookies([
    {
      name: COOKIE_NAME,
      value: fakeToken(Math.floor(Date.now() / 1000) - 60),
      url: baseURL!,
    },
  ]);
  await page.goto("/delivery?state=SP");
  await expect(page).toHaveURL(/\/login\?reason=expired&next=%2Fdelivery%3Fstate%3DSP$/);
  await expect(page.getByRole("status")).toContainText("Your session ended after 30 minutes");
  await page.getByLabel("Email").fill(email("analyst"));
  await page.getByLabel("Password").fill(password("analyst"));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/delivery\?state=SP$/);
});

test("a token the API refuses ends the session the same way", async ({
  page,
  context,
  baseURL,
}) => {
  // Not expired by its own claim, but the signature is wrong: only the API can tell.
  await context.addCookies([
    { name: COOKIE_NAME, value: fakeToken(Math.floor(Date.now() / 1000) + 600), url: baseURL! },
  ]);
  await page.goto("/satisfaction");
  await expect(page).toHaveURL(/\/login\?reason=expired&next=%2Fsatisfaction$/);
  expect((await context.cookies()).find((c) => c.name === COOKIE_NAME)).toBeUndefined();
});

test("filters live in the URL and survive a reload", async ({ page }) => {
  await signIn(page, "analyst", "/login?next=%2Fdelivery");
  await openFilters(page);
  await page.getByRole("combobox", { name: "Customer state" }).selectOption("SP");
  await expect(page).toHaveURL(/\/delivery\?.*state=SP/);
  await page.reload();
  await expect(page.getByRole("combobox", { name: "Customer state" })).toHaveValue("SP");
  await expect(page.locator("[data-chart=delivery-headline]")).toContainText(
    "Customer state: São Paulo (SP)",
  );
  // Navigation keeps the period and state.
  await page
    .getByRole("navigation", { name: "Dashboards" })
    .getByRole("link", { name: "Customer satisfaction" })
    .click();
  await expect(page).toHaveURL(/\/satisfaction\?.*state=SP/);
});

test("an invalid filter in a shared link is ignored and named", async ({ page }) => {
  await signIn(page, "analyst", "/login?next=%2Fdelivery%3Fstate%3DXX");
  await expect(page.getByText("Ignored an invalid filter:")).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Customer state" })).toHaveValue("");
});

test("sign-out refuses a cross-site POST (Server Action origin check)", async ({
  page,
  baseURL,
}) => {
  await signIn(page, "exec");
  // Capture the real sign-out request, then replay it from a foreign origin.
  let captured: { url: string; headers: Record<string, string>; body: string | null } | null = null;
  await page.route("**/*", async (route) => {
    const request = route.request();
    if (request.method() === "POST" && request.headers()["next-action"]) {
      captured = { url: request.url(), headers: request.headers(), body: request.postData() };
      await route.abort();
      return;
    }
    await route.continue();
  });
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect.poll(() => captured).not.toBeNull();
  await page.unroute("**/*");
  const replay = captured!;
  const forged = await page.request.fetch(replay.url, {
    method: "POST",
    headers: { ...replay.headers, origin: "https://evil.example" },
    data: replay.body ?? "",
    maxRedirects: 0,
  });
  expect(forged.status()).toBeGreaterThanOrEqual(400);
  // Still signed in.
  const after = await page.goto("/sales");
  expect(after?.status()).toBe(200);
  expect(new URL(page.url()).pathname).toBe("/sales");
  expect(baseURL).toBeTruthy();
});

test("a forged X-Forwarded-For from the browser never reaches the API", async ({
  browser,
  request,
}) => {
  const victim = `forged-${Date.now()}@coreops.example`;
  const context = await browser.newContext({
    extraHTTPHeaders: {
      "X-Forwarded-For": "6.6.6.6",
      "X-Real-IP": "7.7.7.7",
      Forwarded: "for=8.8.8.8",
    },
  });
  const page = await context.newPage();
  await page.goto("/login");
  await page.getByLabel("Email").fill(victim);
  await page.getByLabel("Password").fill("wrong-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toBeVisible();
  await context.close();

  // Read the audit row as admin, straight from the API.
  const login = await request.post(`${API_URL}/v1/auth/login`, {
    form: { username: email("admin"), password: password("admin") },
  });
  const token = (await login.json()).access_token as string;
  const audit = await request.get(`${API_URL}/v1/admin/audit-log`, {
    params: { event: "login_failed", user_email: victim },
    headers: { Authorization: `Bearer ${token}` },
  });
  const rows = (await audit.json()).data as { client_ip: string | null }[];
  expect(rows).toHaveLength(1);
  expect(rows[0].client_ip).toBeTruthy();
  expect(["6.6.6.6", "7.7.7.7", "8.8.8.8", "172.31.250.10"]).not.toContain(rows[0].client_ip);
});
