"use client";

import {
  ChartLine,
  LayoutDashboard,
  MessagesSquare,
  Star,
  Store,
  Truck,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";

import { hrefWithFilters, type AppPage, type PageId } from "@/lib/pages";

const ICONS: Record<PageId, LucideIcon> = {
  overview: LayoutDashboard,
  sales: ChartLine,
  delivery: Truck,
  satisfaction: Star,
  sellers: Store,
  ask: MessagesSquare,
};

const GROUPS: { kind: AppPage["kind"]; label: string }[] = [
  { kind: "home", label: "Home" },
  { kind: "dashboard", label: "Dashboards" },
  { kind: "assistant", label: "Assistant" },
];

/**
 * The labelled left rail: Overview, the dashboards and Ask CoreOps, each group its own
 * navigation landmark. Lists only the pages the role can open (the server passes them in).
 * Links keep the period and customer state.
 */
export function AppNav({ pages, onNavigate }: { pages: AppPage[]; onNavigate?: () => void }) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  return (
    <div className="flex flex-col gap-6">
      {GROUPS.map(({ kind, label }) => {
        const group = pages.filter((p) => p.kind === kind);
        if (group.length === 0) return null;
        return (
          <nav key={kind} aria-label={label}>
            {kind !== "home" && <p className="px-3 pb-1 text-xs text-ink-muted">{label}</p>}
            <ul className="flex flex-col gap-0.5">
              {group.map((page) => {
                const Icon = ICONS[page.id];
                const current = pathname === page.path;
                return (
                  <li key={page.id}>
                    <Link
                      href={hrefWithFilters(page, searchParams)}
                      aria-current={current ? "page" : undefined}
                      onClick={onNavigate}
                      className={`flex items-center gap-3 rounded-control px-3 py-2 text-base ${
                        current
                          ? "bg-surface font-semibold text-brand-strong shadow-[inset_3px_0_0_var(--co-primary)]"
                          : "text-ink-secondary hover:bg-surface/70 hover:text-ink"
                      }`}
                    >
                      <Icon aria-hidden className="size-4 shrink-0" />
                      {page.title}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>
        );
      })}
    </div>
  );
}
