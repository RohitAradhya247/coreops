import { describe, expect, it } from "vitest";

import type { Permission, Role } from "@/lib/api/types";

import { PAGES, landingPath, loginUrl, pageForPath, pagesFor, safeNext } from "./pages";

/** The API's role → permission map (services/api/src/coreops_api/auth/permissions.py). */
const EVERY: Permission[] = ["meta:read", "summary:read", "catalog:read"];
const ROLE_PERMISSIONS: Record<Role, Permission[]> = {
  exec: [...EVERY, "sales:read", "sellers:read"],
  support: [...EVERY, "orders:read", "reviews:read", "customers:read"],
  analyst: [
    ...EVERY,
    "sales:read",
    "sellers:read",
    "orders:read",
    "reviews:read",
    "customers:read",
  ],
  admin: [
    ...EVERY,
    "sales:read",
    "sellers:read",
    "orders:read",
    "reviews:read",
    "customers:read",
    "audit:read",
    "users:read",
  ],
};

describe("pagesFor", () => {
  it.each([
    ["exec", ["sales", "delivery", "satisfaction", "sellers"]],
    ["analyst", ["sales", "delivery", "satisfaction", "sellers"]],
    ["admin", ["sales", "delivery", "satisfaction", "sellers"]],
    ["support", ["delivery", "satisfaction"]],
  ] as const)("%s sees %j", (role, ids) => {
    expect(pagesFor(ROLE_PERMISSIONS[role]).map((p) => p.id)).toEqual(ids);
  });

  it("lands each role on its first page", () => {
    expect(landingPath(ROLE_PERMISSIONS.exec)).toBe("/sales");
    expect(landingPath(ROLE_PERMISSIONS.support)).toBe("/delivery");
    expect(landingPath([])).toBeNull();
  });
});

describe("safeNext", () => {
  it.each([
    ["/sales", "/sales"],
    ["/sales?from=2017-01-01&state=SP", "/sales?from=2017-01-01&state=SP"],
    ["/", "/"],
  ])("accepts %s", (input, expected) => {
    expect(safeNext(input)).toBe(expected);
  });

  it.each([
    "https://evil.example/sales",
    "//evil.example/sales",
    "/\\evil.example",
    "\\\\evil.example",
    "javascript:alert(1)",
    "/admin",
    "sales",
    "",
    null,
    undefined,
  ])("refuses %s", (input) => {
    expect(safeNext(input)).toBeNull();
  });
});

describe("loginUrl", () => {
  it("carries the reason and a safe next only", () => {
    expect(loginUrl("expired", "/sales?state=SP")).toBe(
      "/login?reason=expired&next=%2Fsales%3Fstate%3DSP",
    );
    expect(loginUrl(null, "//evil.example")).toBe("/login");
    expect(loginUrl("signed_out", null)).toBe("/login?reason=signed_out");
    expect(loginUrl(null, "/")).toBe("/login");
  });
});

describe("registry", () => {
  it("has unique ids and paths, all findable", () => {
    expect(new Set(PAGES.map((p) => p.id)).size).toBe(PAGES.length);
    for (const page of PAGES) expect(pageForPath(page.path)).toBe(page);
  });
});
