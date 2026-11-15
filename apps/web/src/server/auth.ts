import "server-only";

import { forbidden, redirect } from "next/navigation";
import { cache } from "react";

import type { ApiFailure } from "@/lib/api/failure";
import type { Me, Permission } from "@/lib/api/types";
import { loginUrl, pageById, type PageId } from "@/lib/pages";
import { tokenExpiry } from "@/lib/session";

import { createApiClient, settle, type ApiClient } from "./api";
import { clientAddress, currentPath, readToken } from "./session";

export interface Session {
  me: Me;
  /** Token expiry in ms since the epoch; the only part of the token the browser ever gets. */
  expiresAt: number | null;
}

/** An API client for this request: the cookie's token and the resolved client address. */
export const apiForRequest = cache(async (): Promise<ApiClient> => {
  return createApiClient({ token: await readToken(), clientAddress: await clientAddress() });
});

/** Send the user to sign in, coming back to this page afterwards. */
export async function redirectToLogin(reason: "expired" | null): Promise<never> {
  redirect(loginUrl(reason, await currentPath()));
}

/** A 401 anywhere means the session is over: expired, tampered, user deactivated or role changed. */
export async function handleUnauthorized(failure: ApiFailure): Promise<void> {
  if (failure.kind === "unauthorized") await redirectToLogin("expired");
}

/**
 * Who is signed in, from GET /v1/auth/me (the API re-reads the user, so a role change applies on
 * the next page load). Once per request. No cookie → sign in; 401 → "your session ended".
 */
export const getSession = cache(async (): Promise<Session> => {
  const token = await readToken();
  if (!token) return redirectToLogin(null);
  const api = await apiForRequest();
  const result = await settle(api.GET("/v1/auth/me"), "auth_me");
  if (!result.ok) {
    await handleUnauthorized(result.failure);
    throw new Error(`Could not load the session: ${result.failure.message}`);
  }
  const exp = tokenExpiry(token);
  return { me: result.data, expiresAt: exp === null ? null : exp * 1000 };
});

export function hasPermission(session: Session, permission: Permission): boolean {
  return session.me.permissions.includes(permission);
}

/**
 * Page guard. Call at the top of a page, before any Suspense boundary, so forbidden() can still
 * set a real 403 status.
 */
export async function requirePage(id: PageId): Promise<Session> {
  const session = await getSession();
  if (!hasPermission(session, pageById(id).permission)) forbidden();
  return session;
}
