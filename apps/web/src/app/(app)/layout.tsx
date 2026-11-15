import Link from "next/link";
import type { ReactNode } from "react";

import { pagesFor } from "@/lib/pages";
import { getSession } from "@/server/auth";

import { logout } from "./actions";

/** Signed-in shell: navigation shows only the pages this role can open. */
export default async function AppLayout({ children }: { children: ReactNode }) {
  const session = await getSession();
  return (
    <div className="flex min-h-full flex-col">
      <header className="flex items-center gap-4 border-b p-4">
        <nav aria-label="Dashboards">
          <ul className="flex gap-4">
            {pagesFor(session.me.permissions).map((page) => (
              <li key={page.id}>
                <Link href={page.path}>{page.title}</Link>
              </li>
            ))}
          </ul>
        </nav>
        <form action={logout} className="ml-auto">
          <button type="submit">Sign out</button>
        </form>
      </header>
      <main id="main" className="flex-1 p-6">
        {children}
      </main>
    </div>
  );
}
