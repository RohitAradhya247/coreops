/**
 * Session cookie rules, as pure functions (used by proxy.ts and the server session module).
 * The cookie holds the API's JWT as issued; the web server never verifies it (it has no JWT
 * secret). The API verifies it on every call. See docs/plans/phase-3.md, section 1.
 */

/** Request header proxy.ts sets to the page's path + query, so server code can return to it. */
export const PATH_HEADER = "x-coreops-path";

/** The cookie outlives the token by this much, so an expired session can be explained. */
export const EXPIRED_GRACE_SECONDS = 12 * 60 * 60;

export interface SessionCookieOptions {
  httpOnly: true;
  secure: boolean;
  sameSite: "lax";
  path: "/";
  maxAge: number;
}

/** SESSION_COOKIE_SECURE is true unless set to exactly "false". */
export function cookieIsSecure(env: string | undefined): boolean {
  return env !== "false";
}

/** `__Host-` requires Secure, Path=/ and no Domain, so it is used only with Secure. */
export function sessionCookieName(secure: boolean): string {
  return secure ? "__Host-coreops_session" : "coreops_session";
}

export function sessionCookieOptions(
  secure: boolean,
  expiresInSeconds: number,
): SessionCookieOptions {
  return {
    httpOnly: true,
    secure,
    sameSite: "lax",
    path: "/",
    maxAge: Math.max(0, Math.floor(expiresInSeconds)) + EXPIRED_GRACE_SECONDS,
  };
}

function base64UrlDecode(segment: string): string {
  const base64 = segment.replaceAll("-", "+").replaceAll("_", "/");
  const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
  return atob(padded);
}

/**
 * The token's `exp` (seconds since the epoch), read WITHOUT verifying the signature. Only used
 * to decide whether to say "your session ended"; the API is the authority on validity.
 */
export function tokenExpiry(token: string | null | undefined): number | null {
  const payload = token?.split(".")[1];
  if (!payload) return null;
  try {
    const claims: unknown = JSON.parse(base64UrlDecode(payload));
    const exp = (claims as { exp?: unknown } | null)?.exp;
    return typeof exp === "number" && Number.isFinite(exp) ? exp : null;
  } catch {
    return null;
  }
}

/** True when the token is unreadable or its exp has passed. */
export function tokenExpired(token: string, nowSeconds: number): boolean {
  const exp = tokenExpiry(token);
  return exp === null || exp <= nowSeconds;
}
