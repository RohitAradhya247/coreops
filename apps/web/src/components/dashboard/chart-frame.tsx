import type { ReactNode } from "react";

import type { Scope } from "@/lib/api/types";
import { formatDay } from "@/lib/format/dates";
import { chartSpec } from "@/lib/trace/registry";

import { DataTable, type TableData } from "./data-table";

interface ChartFrameProps {
  /** Chart id in src/lib/trace/charts.json. */
  chartId: string;
  title: string;
  subtitle?: string;
  /** The requests actually made, as requestLine() writes them. */
  requests: string[];
  scope?: Scope | null;
  filtersApplied: string[];
  notes?: string[];
  table?: TableData | null;
  children: ReactNode;
  /** Two-column charts sit side by side on wide screens. */
  wide?: boolean;
}

/**
 * One chart with everything needed to trust it: what was filtered, any clipping or sample
 * notes, the numbers as a table, and its Source (request, mart, SQL). <details> elements work
 * with the keyboard and without JavaScript.
 */
export function ChartFrame({
  chartId,
  title,
  subtitle,
  requests,
  scope,
  filtersApplied,
  notes = [],
  table,
  children,
  wide = false,
}: ChartFrameProps) {
  const spec = chartSpec(chartId);
  const headingId = `${chartId}-title`;
  return (
    <section
      aria-labelledby={headingId}
      data-chart={chartId}
      className={`flex min-w-0 flex-col gap-3 border-t border-rule pt-5 ${wide ? "lg:col-span-2" : ""}`}
    >
      <div>
        <h2 id={headingId} className="text-lg font-semibold text-ink">
          {title}
        </h2>
        {subtitle && <p className="text-sm text-ink-secondary">{subtitle}</p>}
      </div>
      {notes.length > 0 && (
        <ul className="flex flex-col gap-1 text-sm text-caution-text">
          {notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
      <div className="min-w-0">{children}</div>
      <p className="text-xs text-ink-muted">Filters applied: {filtersApplied.join(" · ")}</p>
      <div className="flex flex-col gap-2 text-sm">
        {table && table.rows.length > 0 && (
          <details className="group">
            <summary className="cursor-pointer text-brand-strong underline-offset-4 hover:underline">
              Show the numbers as a table
            </summary>
            <div className="mt-2">
              <DataTable caption={title} table={table} />
            </div>
          </details>
        )}
        <details>
          <summary className="cursor-pointer text-brand-strong underline-offset-4 hover:underline">
            Source
          </summary>
          <dl className="mt-2 grid gap-x-4 gap-y-2 rounded-md bg-surface p-3 text-xs text-ink-secondary sm:grid-cols-[8rem_1fr]">
            <dt className="font-semibold text-ink">
              {requests.length > 1 ? "Requests" : "Request"}
            </dt>
            <dd className="min-w-0">
              {requests.map((line) => (
                <code key={line} className="block break-all text-ink">
                  {line}
                </code>
              ))}
            </dd>
            <dt className="font-semibold text-ink">Mart</dt>
            <dd>
              <code className="text-ink">{spec.mart}</code>
            </dd>
            {scope && (
              <>
                <dt className="font-semibold text-ink">Scope</dt>
                <dd>{describeScope(scope)}</dd>
              </>
            )}
            <dt className="font-semibold text-ink">In the web app</dt>
            <dd>{spec.web}</dd>
            <dt className="font-semibold text-ink">Equivalent SQL</dt>
            <dd className="min-w-0">
              <pre className="overflow-x-auto whitespace-pre-wrap break-words text-ink">
                {spec.sql}
              </pre>
            </dd>
          </dl>
        </details>
      </div>
    </section>
  );
}

function describeScope(scope: Scope): string {
  const parts = [`as of ${formatDay(scope.as_of_date)}`];
  if (scope.window) parts.push(`window ${scope.window}`);
  if (scope.maturity) parts.push(`${scope.maturity} orders`);
  if (scope.effective_date_from && scope.effective_date_to) {
    parts.push(
      `counted ${formatDay(scope.effective_date_from)} to ${formatDay(scope.effective_date_to)}`,
    );
  }
  return parts.join(", ");
}

/**
 * The clipping note: a delivery or review range that runs past the maturity cut-off is counted
 * only up to it (the API reports where it stopped in scope.effective_date_to).
 */
export function clipNote(scope: Scope | null | undefined, requestedTo: string): string | null {
  const effective = scope?.effective_date_to;
  if (!effective || effective >= requestedTo) return null;
  if (scope.effective_date_from && scope.effective_date_from > effective) {
    return `No order in this range is mature yet: delivery and review figures count orders placed up to ${formatDay(effective)} (${scope.outcome_maturity_days}-day maturity).`;
  }
  return `Counted to ${formatDay(effective)}: later orders haven't had ${scope.outcome_maturity_days} days to be delivered and reviewed.`;
}
