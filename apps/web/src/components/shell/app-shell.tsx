"use client";

import { Menu, X } from "lucide-react";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import type { AppPage } from "@/lib/pages";
import type { ThemeChoice } from "@/lib/theme/tokens";

import { AppNav } from "./app-nav";
import { CommandPalette } from "./command-palette";
import { ThemeToggle } from "./theme-toggle";

interface AppShellProps {
  pages: AppPage[];
  /** Email, role, session timer and sign out, rendered on the server. */
  account: ReactNode;
  theme: ThemeChoice;
  nonce?: string;
  children: ReactNode;
  footer: ReactNode;
}

/**
 * The signed-in frame (docs/plans/phase-4.5.md, section 2): the labelled left rail on wide
 * screens, and a top bar with the Cmd+K search, the theme toggle and the account. On phones the
 * rail becomes a menu under the top bar.
 */
export function AppShell({ pages, account, theme, nonce, children, footer }: AppShellProps) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex min-h-full flex-1 flex-col lg:flex-row">
      {/* The rail stretches to the page's full height; its content stays in view. */}
      <aside className="hidden lg:block lg:w-60 lg:shrink-0 lg:border-r lg:border-rule lg:bg-sunken">
        <div className="sticky top-0 flex max-h-dvh flex-col overflow-y-auto">
          <Link href="/" className="px-6 pt-6 pb-8 text-xl font-semibold tracking-tight text-ink">
            CoreOps
          </Link>
          <div className="px-3 pb-6">
            <AppNav pages={pages} />
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 border-b border-rule bg-paper/95 backdrop-blur">
          <div className="flex items-center gap-3 px-4 py-2.5 sm:px-6 lg:px-10">
            <Link href="/" className="text-lg font-semibold tracking-tight text-ink lg:hidden">
              CoreOps
            </Link>
            <div className="ml-auto lg:ml-0 lg:flex-1">
              <CommandPalette pages={pages} nonce={nonce} />
            </div>
            <div className="flex items-center gap-3">
              <ThemeToggle initial={theme} />
              <div className="hidden lg:block">{account}</div>
              <button
                type="button"
                className="inline-flex size-10 items-center justify-center rounded-control border border-control text-ink lg:hidden"
                aria-expanded={open}
                aria-controls="app-nav-panel"
                onClick={() => setOpen((v) => !v)}
              >
                {open ? (
                  <X aria-hidden className="size-5" />
                ) : (
                  <Menu aria-hidden className="size-5" />
                )}
                <span className="sr-only">{open ? "Close menu" : "Open menu"}</span>
              </button>
            </div>
          </div>
          <div
            id="app-nav-panel"
            className={`${open ? "flex" : "hidden"} flex-col gap-6 border-t border-rule bg-sunken px-4 py-4 lg:hidden`}
          >
            <AppNav pages={pages} onNavigate={() => setOpen(false)} />
            <div className="border-t border-rule pt-4">{account}</div>
          </div>
        </header>
        <main
          id="main"
          tabIndex={-1}
          className="mx-auto w-full max-w-[1320px] flex-1 px-4 py-6 sm:px-6 lg:px-10 lg:py-10"
        >
          {children}
        </main>
        <footer className="mx-auto w-full max-w-[1320px] px-4 pb-6 text-xs text-ink-muted sm:px-6 lg:px-10">
          {footer}
        </footer>
      </div>
    </div>
  );
}
