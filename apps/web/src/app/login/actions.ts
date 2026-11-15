"use server";

import { redirect } from "next/navigation";

import type { ApiFailure } from "@/lib/api/failure";
import { safeNext } from "@/lib/pages";
import { createApiClient, settle } from "@/server/api";
import { log } from "@/server/log";
import { clientAddress, writeSession } from "@/server/session";

export interface LoginState {
  error: string | null;
  email: string;
}

/** What the sign-in form says for each way the API can refuse (plan section 1). */
export async function loginMessage(failure: ApiFailure): Promise<string> {
  switch (failure.kind) {
    case "unauthorized":
      return "Email or password is incorrect.";
    case "rate_limited": {
      const minutes = Math.max(1, Math.ceil((failure.retryAfterSeconds ?? 900) / 60));
      return `Too many failed sign-ins. Try again in ${minutes} minute${minutes === 1 ? "" : "s"}.`;
    }
    case "validation":
      return "Enter your email and password.";
    default:
      return "CoreOps can't reach the data service. Try again shortly.";
  }
}

/**
 * Sign in. Runs on the server: the token goes straight from the API into the httpOnly cookie
 * and is never returned to the browser. Next.js only accepts Server Actions as same-origin POSTs
 * (it compares Origin with Host), which is the CSRF protection here, with SameSite=Lax.
 */
export async function login(_previous: LoginState, form: FormData): Promise<LoginState> {
  const email = String(form.get("email") ?? "").trim();
  const password = String(form.get("password") ?? "");
  const next = safeNext(String(form.get("next") ?? ""));
  if (!email || !password) return { error: "Enter your email and password.", email };

  const api = createApiClient({ clientAddress: await clientAddress() });
  const result = await settle(
    api.POST("/v1/auth/login", {
      body: { username: email, password, scope: "" },
      bodySerializer: (body) => new URLSearchParams(body as Record<string, string>),
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
    }),
    "auth_login",
  );
  if (!result.ok) return { error: await loginMessage(result.failure), email };

  await writeSession(result.data.access_token, result.data.expires_in);
  log("info", "signed_in", { role: result.data.role });
  // "/" sends each role to the first page it can open.
  redirect(next ?? "/");
}
