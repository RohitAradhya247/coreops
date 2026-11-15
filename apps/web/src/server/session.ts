import "server-only";

import { cookies, headers } from "next/headers";

import {
  PATH_HEADER,
  cookieIsSecure,
  sessionCookieName,
  sessionCookieOptions,
} from "@/lib/session";

function secure(): boolean {
  return cookieIsSecure(process.env.SESSION_COOKIE_SECURE);
}

export function cookieName(): string {
  return sessionCookieName(secure());
}

/** The API token from the httpOnly cookie, or null. Never sent to the browser. */
export async function readToken(): Promise<string | null> {
  return (await cookies()).get(cookieName())?.value ?? null;
}

/** Server Actions only (Next allows cookie writes there and in route handlers). */
export async function writeSession(token: string, expiresInSeconds: number): Promise<void> {
  (await cookies()).set(cookieName(), token, sessionCookieOptions(secure(), expiresInSeconds));
}

/** Server Actions only. */
export async function clearSession(): Promise<void> {
  (await cookies()).delete({ name: cookieName(), path: "/", secure: secure() });
}

/** The address server.mjs resolved for this request (exactly one, or null). */
export async function clientAddress(): Promise<string | null> {
  return (await headers()).get("x-forwarded-for");
}

/** The current page's path + query, as proxy.ts recorded it. */
export async function currentPath(): Promise<string | null> {
  return (await headers()).get(PATH_HEADER);
}
