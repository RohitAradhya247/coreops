"use server";

import { redirect } from "next/navigation";

import { loginUrl } from "@/lib/pages";
import { clearSession } from "@/server/session";

/**
 * Sign out: drop the cookie. The API has no revocation (tokens are stateless), so a token copied
 * before this stays valid until it expires; the httpOnly cookie is what stops it being copied.
 */
export async function logout(): Promise<void> {
  await clearSession();
  redirect(loginUrl("signed_out", null));
}
