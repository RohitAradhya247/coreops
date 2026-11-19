/**
 * The one page registry. Navigation, the landing page after sign-in, the page guard and the
 * `next` check all read it, so they can't disagree (docs/plans/phase-3.md, section 3).
 */

import type { Permission } from "@/lib/api/types";

export type PageId = "overview" | "sales" | "delivery" | "satisfaction" | "sellers" | "ask";

export interface AppPage {
  id: PageId;
  /**
   * "home" is the Overview landing page (Phase 4.5), listed on its own; dashboards under
   * "Dashboards"; the chatbot under "Assistant" (Phase 4).
   */
  kind: "home" | "dashboard" | "assistant";
  path: `/${string}`;
  title: string;
  /** One line under the title. */
  summary: string;
  permission: Permission;
  /** URL filter keys this page accepts; nav links carry over the ones both pages accept. */
  filterKeys: readonly string[];
}

export const PAGES: readonly AppPage[] = [
  {
    id: "overview",
    kind: "home",
    path: "/overview",
    title: "Overview",
    summary: "The last 90 days against the 90 before, for the figures your role can see.",
    // Every role has summary:read; the page shows sales cards only with sales:read.
    permission: "summary:read",
    filterKeys: ["measure"],
  },
  {
    id: "sales",
    kind: "dashboard",
    path: "/sales",
    title: "Sales overview",
    summary: "Gross merchandise value, orders and basket size over the core window.",
    permission: "sales:read",
    filterKeys: ["from", "to", "state", "category", "grain"],
  },
  {
    id: "delivery",
    kind: "dashboard",
    path: "/delivery",
    title: "Delivery performance",
    summary: "How often orders arrive late, and how long they take, for mature orders.",
    permission: "summary:read",
    filterKeys: ["from", "to", "state", "seller_state"],
  },
  {
    id: "satisfaction",
    kind: "dashboard",
    path: "/satisfaction",
    title: "Customer satisfaction",
    summary: "Review scores for mature orders, by month and by customer state.",
    permission: "summary:read",
    filterKeys: ["from", "to", "state"],
  },
  {
    id: "sellers",
    kind: "dashboard",
    path: "/sellers",
    title: "Seller performance",
    summary: "Each seller's sales, late-delivery rate and review score.",
    permission: "sellers:read",
    filterKeys: ["seller_state", "min_orders", "sort", "page"],
  },
  {
    id: "ask",
    kind: "assistant",
    path: "/ask",
    title: "Ask CoreOps",
    summary:
      "Questions about the data and the company documents, answered with the SQL and sources.",
    permission: "chat:use",
    filterKeys: [],
  },
];

/** Company document pages (citation links from the chatbot): /docs/<slug>. */
const DOCUMENT_PATH = /^\/docs\/[a-z0-9-]{1,64}$/;

export function pageById(id: PageId): AppPage {
  const page = PAGES.find((p) => p.id === id);
  if (!page) throw new Error(`Unknown page ${id}`);
  return page;
}

export function pageForPath(pathname: string): AppPage | undefined {
  return PAGES.find((p) => p.path === pathname);
}

/** The pages a role with these permissions can open, in navigation order. */
export function pagesFor(permissions: readonly string[]): AppPage[] {
  return PAGES.filter((p) => permissions.includes(p.permission));
}

/** Where to send someone after sign-in, or when they open `/`: Overview, else their first page. */
export function landingPath(permissions: readonly string[]): string | null {
  const pages = pagesFor(permissions);
  return (
    (pages.find((p) => p.kind === "home") ?? pages.find((p) => p.kind === "dashboard") ?? pages[0])
      ?.path ?? null
  );
}

/**
 * A `next` value is used only if it is a known app path on this site: a single leading slash,
 * no scheme or host, no backslash tricks. Returns path + query, or null. Stops open redirects.
 */
export function safeNext(next: string | null | undefined): string | null {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.includes("\\")) return null;
  let url: URL;
  try {
    url = new URL(next, "http://coreops.invalid");
  } catch {
    return null;
  }
  if (url.origin !== "http://coreops.invalid") return null;
  const known =
    url.pathname === "/" || pageForPath(url.pathname) || DOCUMENT_PATH.test(url.pathname);
  if (!known) return null;
  return `${url.pathname}${url.search}`;
}

/** Filters that mean the same thing on every page that accepts them. */
const SHARED_FILTERS = ["from", "to", "state"] as const;

/** Link to `target`, carrying over the shared filters it accepts (so the period is kept). */
export function hrefWithFilters(target: AppPage, current: URLSearchParams): string {
  const params = new URLSearchParams();
  for (const key of SHARED_FILTERS) {
    const value = current.get(key);
    if (value && target.filterKeys.includes(key)) params.set(key, value);
  }
  const query = params.toString();
  return query ? `${target.path}?${query}` : target.path;
}

/** Login URL that brings the user back to `returnTo` afterwards. */
export function loginUrl(reason: "expired" | "signed_out" | null, returnTo: string | null): string {
  const params = new URLSearchParams();
  if (reason) params.set("reason", reason);
  const next = safeNext(returnTo);
  if (next && next !== "/") params.set("next", next);
  const query = params.toString();
  return query ? `/login?${query}` : "/login";
}
