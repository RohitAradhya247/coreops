"use client";

import { Menu, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useState, type ReactNode } from "react";

import { hrefWithFilters, type AppPage } from "@/lib/pages";

interface AppNavProps {
  pages: AppPage[];
  /** Account block (email, role, session timer, sign out), rendered on the server. */
  account: ReactNode;
}

/**
 * Left rail on wide screens; a top bar with a menu button on phones. Lists only the pages the
 * role can open (the server passes them in). Links keep the period and customer state.
 */
export function AppNav({ pages, account }: AppNavProps) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [open, setOpen] = useState(false);

  return (
    <div className="border-b border-rule bg-paper lg:sticky lg:top-0 lg:h-dvh lg:w-60 lg:shrink-0 lg:border-r lg:border-b-0">
      <div className="flex items-center justify-between px-4 py-3 lg:px-6 lg:pt-8 lg:pb-6">
        <Link href="/" className="text-lg font-semibold tracking-tight text-ink">
          CoreOps
        </Link>
        <button
          type="button"
          className="inline-flex size-10 items-center justify-center rounded-md border border-control lg:hidden"
          aria-expanded={open}
          aria-controls="app-nav-panel"
          onClick={() => setOpen((v) => !v)}
        >
          {open ? <X aria-hidden className="size-5" /> : <Menu aria-hidden className="size-5" />}
          <span className="sr-only">{open ? "Close menu" : "Open menu"}</span>
        </button>
      </div>
      <div
        id="app-nav-panel"
        className={`${open ? "flex" : "hidden"} flex-col gap-6 px-4 pb-4 lg:flex lg:h-[calc(100dvh-5.5rem)] lg:px-3 lg:pb-6`}
      >
        <NavGroup
          label="Dashboards"
          pages={pages.filter((p) => p.kind === "dashboard")}
          pathname={pathname}
          searchParams={searchParams}
          onNavigate={() => setOpen(false)}
        />
        <NavGroup
          label="Assistant"
          pages={pages.filter((p) => p.kind === "assistant")}
          pathname={pathname}
          searchParams={searchParams}
          onNavigate={() => setOpen(false)}
        />
        <div className="mt-auto border-t border-rule pt-4 lg:px-3">{account}</div>
      </div>
    </div>
  );
}

function NavGroup({
  label,
  pages,
  pathname,
  searchParams,
  onNavigate,
}: {
  label: string;
  pages: AppPage[];
  pathname: string;
  searchParams: URLSearchParams;
  onNavigate: () => void;
}) {
  if (pages.length === 0) return null;
  return (
    <nav aria-label={label}>
      <p className="px-3 pb-1 text-xs font-semibold tracking-wide text-ink-muted uppercase">
        {label}
      </p>
      <ul className="flex flex-col gap-1">
        {pages.map((page) => {
          const current = pathname === page.path;
          return (
            <li key={page.id}>
              <Link
                href={hrefWithFilters(page, searchParams)}
                aria-current={current ? "page" : undefined}
                onClick={onNavigate}
                className={`block rounded-md px-3 py-2 text-[0.95rem] ${
                  current
                    ? "bg-brand-wash font-semibold text-brand-strong"
                    : "text-ink-secondary hover:bg-brand-wash/60 hover:text-ink"
                }`}
              >
                {page.title}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
