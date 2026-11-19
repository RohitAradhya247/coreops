import { cookies, headers } from "next/headers";
import type { ReactNode } from "react";

import { AppShell } from "@/components/shell/app-shell";
import { SessionTimer } from "@/components/shell/session-timer";
import { pagesFor } from "@/lib/pages";
import { THEME_COOKIE, parseThemeChoice } from "@/lib/theme/tokens";
import { getSession } from "@/server/auth";

import { logout } from "./actions";

const ROLE_LABELS: Record<string, string> = {
  exec: "Executive",
  analyst: "Analyst",
  support: "Support",
  admin: "Admin",
};

/** Signed-in shell. Navigation and the Cmd+K palette show only the pages this role can open. */
export default async function AppLayout({ children }: { children: ReactNode }) {
  const [session, headerList, cookieStore] = await Promise.all([
    getSession(),
    headers(),
    cookies(),
  ]);
  const role = ROLE_LABELS[session.me.role] ?? session.me.role;
  const account = (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
      <div className="flex flex-col leading-tight lg:items-end">
        <p className="break-all text-ink">{session.me.email}</p>
        <div className="flex flex-wrap gap-x-2 text-ink-muted">
          <span>{role}</span>
          <SessionTimer expiresAt={session.expiresAt} />
        </div>
      </div>
      <form action={logout}>
        <button
          type="submit"
          className="h-9 rounded-control border border-control px-3 whitespace-nowrap text-ink hover:bg-brand-wash"
        >
          Sign out
        </button>
      </form>
    </div>
  );
  return (
    <AppShell
      pages={pagesFor(session.me.permissions)}
      account={account}
      theme={parseThemeChoice(cookieStore.get(THEME_COOKIE)?.value)}
      nonce={headerList.get("x-nonce") ?? undefined}
      footer="Data: Olist Brazilian E-Commerce Public Dataset, CC BY-NC-SA 4.0."
    >
      {children}
    </AppShell>
  );
}
