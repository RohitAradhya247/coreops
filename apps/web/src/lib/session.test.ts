import { describe, expect, it } from "vitest";

import {
  EXPIRED_GRACE_SECONDS,
  cookieIsSecure,
  sessionCookieName,
  sessionCookieOptions,
  tokenExpired,
  tokenExpiry,
} from "./session";

function fakeJwt(claims: Record<string, unknown>): string {
  const encode = (value: object) =>
    btoa(JSON.stringify(value)).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
  return `${encode({ alg: "HS256", typ: "JWT" })}.${encode(claims)}.signature`;
}

describe("session cookie", () => {
  it("is secure unless explicitly set to false", () => {
    expect(cookieIsSecure(undefined)).toBe(true);
    expect(cookieIsSecure("true")).toBe(true);
    expect(cookieIsSecure("0")).toBe(true);
    expect(cookieIsSecure("false")).toBe(false);
  });

  it("uses the __Host- prefix only with Secure", () => {
    expect(sessionCookieName(true)).toBe("__Host-coreops_session");
    expect(sessionCookieName(false)).toBe("coreops_session");
  });

  it.each([true, false])(
    "is httpOnly, Lax, path / and outlives the token (secure=%s)",
    (secure) => {
      expect(sessionCookieOptions(secure, 1800)).toEqual({
        httpOnly: true,
        secure,
        sameSite: "lax",
        path: "/",
        maxAge: 1800 + EXPIRED_GRACE_SECONDS,
      });
    },
  );
});

describe("tokenExpiry", () => {
  it("reads exp without verifying", () => {
    expect(tokenExpiry(fakeJwt({ exp: 1_900_000_000, sub: "u" }))).toBe(1_900_000_000);
  });

  it.each([null, undefined, "", "abc", "a.b.c", fakeJwt({ sub: "u" }), fakeJwt({ exp: "soon" })])(
    "is null for %s",
    (token) => {
      expect(tokenExpiry(token)).toBeNull();
    },
  );

  it("treats a past or unreadable exp as expired", () => {
    const now = 1_800_000_000;
    expect(tokenExpired(fakeJwt({ exp: now - 1 }), now)).toBe(true);
    expect(tokenExpired(fakeJwt({ exp: now }), now)).toBe(true);
    expect(tokenExpired(fakeJwt({ exp: now + 60 }), now)).toBe(false);
    expect(tokenExpired("garbage", now)).toBe(true);
  });
});
