import Link from "next/link";

import type { ApiFailure } from "@/lib/api/failure";
import { formatCount } from "@/lib/format/numbers";

import type { NarrowOption } from "@/lib/dashboard";

interface ChartErrorProps {
  failure: ApiFailure;
  /** too_many_rows: narrower ranges to offer. */
  narrow?: NarrowOption[];
  /** Validation errors: a link that clears the filters. */
  resetHref: string;
  /** Retry: the current URL. */
  retryHref: string;
}

/** What went wrong, how to fix it, and the request id for support (plan section 7). */
export function ChartError({ failure, narrow = [], resetHref, retryHref }: ChartErrorProps) {
  let title: string;
  let body: React.ReactNode = null;
  switch (failure.kind) {
    case "forbidden":
      title = "Your role can't see this chart.";
      break;
    case "too_many_rows":
      title = `This view has more rows than one chart can show (API: ${
        failure.rows === null ? "over 1,000" : formatCount(failure.rows)
      } rows, limit 1,000).`;
      body = narrow.length > 0 && (
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span>Narrow the dates:</span>
          {narrow.map((o) => (
            <Link key={o.href} href={o.href} className="font-medium text-brand-strong underline">
              {o.label}
            </Link>
          ))}
        </p>
      );
      break;
    case "validation":
      title = "The filters couldn't be applied.";
      body = (
        <Link href={resetHref} className="font-medium text-brand-strong underline">
          Reset filters
        </Link>
      );
      break;
    case "marts_unavailable":
      title = "The data hasn't been loaded yet.";
      body = <p>Load the data (make data-load, then make dbt-build) and reload this page.</p>;
      break;
    default:
      title = "CoreOps can't reach the data service.";
      body = (
        <Link href={retryHref} className="font-medium text-brand-strong underline">
          Try again
        </Link>
      );
  }
  return (
    <div
      role="alert"
      data-failure={failure.kind}
      className="flex flex-col gap-2 rounded-control border-l-2 border-negative bg-negative-wash px-4 py-3 text-sm text-ink"
    >
      <p className="font-semibold">{title}</p>
      {body}
      {failure.requestId && (
        <p className="text-xs text-ink-muted">
          Request id <code>{failure.requestId}</code>
        </p>
      )}
    </div>
  );
}

/** No rows or n = 0: say so plainly and offer a way out. */
export function ChartEmpty({
  message = "No orders match these filters.",
  filters,
  clearHref,
}: {
  message?: string;
  filters: string[];
  clearHref: string;
}) {
  return (
    <div
      role="status"
      data-empty
      className="flex flex-col gap-2 rounded-control border border-dashed border-rule bg-sunken px-4 py-6 text-sm text-ink-secondary"
    >
      <p className="font-semibold text-ink">{message}</p>
      <p>Active filters: {filters.join(" · ")}</p>
      <Link href={clearHref} className="font-medium text-brand-strong underline">
        Clear the narrowest filter
      </Link>
    </div>
  );
}

/** Same footprint as the chart it stands in for, so nothing jumps when data arrives. */
export function ChartSkeleton({ height = 280, label }: { height?: number; label: string }) {
  return (
    <div
      aria-busy="true"
      aria-live="polite"
      className="flex flex-col gap-3 rounded-panel border border-rule bg-surface p-4 sm:p-5"
    >
      <span className="sr-only">Loading {label}…</span>
      <div className="h-5 w-48 animate-pulse rounded-control bg-sunken" />
      <div className="w-full animate-pulse rounded-control bg-sunken" style={{ height }} />
    </div>
  );
}

/** Values in the URL that were ignored, so a shared link never silently shows something else. */
export function IgnoredFilters({ ignored }: { ignored: string[] }) {
  if (ignored.length === 0) return null;
  return (
    <p
      role="status"
      className="rounded-control border-l-2 border-caution bg-caution-wash px-4 py-2 text-sm text-caution-text"
    >
      Ignored {ignored.length === 1 ? "an invalid filter" : "invalid filters"}:{" "}
      {ignored.map((i) => (
        <code key={i} className="mr-2">
          {i}
        </code>
      ))}
    </p>
  );
}
