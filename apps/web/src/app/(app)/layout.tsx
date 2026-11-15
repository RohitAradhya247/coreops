import type { ReactNode } from "react";

import { AppNav } from "@/components/shell/app-nav";
import { SessionTimer } from "@/components/shell/session-timer";
import { pagesFor } from "@/lib/pages";
import { getSession } from "@/server/auth";

import { logout } from "./actions";

const ROLE_LABELS: Record<string, string> = {
  exec: "Executive",
  analyst: "Analyst",
  support: "Support",
  admin: "Admin",
};

/** Signed-in shell. Navigation shows only the pages this role can open. */
export default async function AppLayout({ children }: { children: ReactNode }) {
  const session = await getSession();
  const account = (
    <div className="flex flex-col gap-2 text-sm">
      <p className="break-all text-ink">{session.me.email}</p>
      <p className="text-ink-muted">{ROLE_LABELS[session.me.role] ?? session.me.role}</p>
      <SessionTimer expiresAt={session.expiresAt} />
      <form action={logout}>
        <button
          type="submit"
          className="mt-1 rounded-md border border-control px-3 py-1.5 text-ink hover:bg-brand-wash"
        >
          Sign out
        </button>
      </form>
    </div>
  );
  return (
    <div className="flex min-h-full flex-col lg:flex-row">
      <AppNav pages={pagesFor(session.me.permissions)} account={account} />
      <div className="flex min-w-0 flex-1 flex-col">
        <main
          id="main"
          tabIndex={-1}
          className="mx-auto w-full max-w-[1240px] flex-1 px-4 py-6 sm:px-6 lg:px-10 lg:py-10"
        >
          {children}
        </main>
        <footer className="mx-auto w-full max-w-[1240px] px-4 pb-6 text-xs text-ink-muted sm:px-6 lg:px-10">
          Data: Olist Brazilian E-Commerce Public Dataset, CC BY-NC-SA 4.0.
        </footer>
      </div>
    </div>
  );
}
