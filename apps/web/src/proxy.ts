import { NextResponse, type NextRequest } from "next/server";

import { loginUrl } from "@/lib/pages";
import { STATIC_SECURITY_HEADERS, buildCsp, makeNonce } from "@/lib/security/headers";
import { PATH_HEADER, cookieIsSecure, sessionCookieName, tokenExpired } from "@/lib/session";

/**
 * Runs before every page request (docs/plans/phase-3.md, sections 1 and 10):
 *  - a fresh CSP nonce and the security headers;
 *  - an optimistic session check: no cookie → sign in; expired token → "your session ended".
 *    The API is still the authority: pages redirect the same way on any 401.
 *  - records the path + query in a request header so server code can return the user to it.
 */

const PUBLIC_PATHS = new Set(["/login"]);

function withSecurityHeaders(response: NextResponse, csp: string): NextResponse {
  response.headers.set("Content-Security-Policy", csp);
  for (const { key, value } of STATIC_SECURITY_HEADERS) response.headers.set(key, value);
  // Signed-in pages carry data for one user; nothing may cache them.
  response.headers.set("Cache-Control", "private, no-store");
  return response;
}

export function proxy(request: NextRequest): NextResponse {
  const nonce = makeNonce();
  const csp = buildCsp({ nonce, dev: process.env.NODE_ENV === "development" });
  const { pathname, search } = request.nextUrl;
  const here = `${pathname}${search}`;
  const cookie = sessionCookieName(cookieIsSecure(process.env.SESSION_COOKIE_SECURE));
  const token = request.cookies.get(cookie)?.value;

  if (!PUBLIC_PATHS.has(pathname)) {
    if (!token) {
      return withSecurityHeaders(
        NextResponse.redirect(new URL(loginUrl(null, here), request.url)),
        csp,
      );
    }
    if (tokenExpired(token, Date.now() / 1000)) {
      const response = NextResponse.redirect(new URL(loginUrl("expired", here), request.url));
      response.cookies.delete(cookie);
      return withSecurityHeaders(response, csp);
    }
  }

  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  // Next reads the nonce from the request's CSP header and applies it to its own scripts.
  requestHeaders.set("Content-Security-Policy", csp);
  requestHeaders.set(PATH_HEADER, here);
  const response = NextResponse.next({ request: { headers: requestHeaders } });
  // A page that found the session over (API 401) sends the user here; drop the dead cookie.
  if (pathname === "/login" && request.nextUrl.searchParams.get("reason") === "expired") {
    response.cookies.delete(cookie);
  }
  return withSecurityHeaders(response, csp);
}

export const config = {
  // Not static files, images or the favicon; and not link prefetches, which need no nonce.
  matcher: [
    {
      source: "/((?!_next/static|_next/image|favicon.ico|.*\\.[a-z0-9]+$).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
