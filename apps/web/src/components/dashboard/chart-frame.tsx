import { Fragment, type ReactNode } from "react";

import type { Scope } from "@/lib/api/types";
import { formatDay } from "@/lib/format/dates";
import { chartSpec } from "@/lib/trace/registry";

import { DataTable, type TableData } from "./data-table";

interface ChartFrameProps {
  /** Chart id in src/lib/trace/charts.json. */
  chartId: string;
  /** Further registry entries this panel reads (e.g. a card's sparkline); shown in Source too. */
  alsoChartIds?: string[];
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
  /** Heading level: 2 for page sections, 3 inside a group (Overview cards). */
  level?: 2 | 3;
}

const TOGGLE =
  "inline-flex cursor-pointer list-none items-center rounded-control border border-rule px-2 py-0.5 text-xs text-brand-strong hover:border-control hover:bg-sunken [&::-webkit-details-marker]:hidden";

/**
 * One chart with everything needed to trust it, in a light panel: the title, any clipping or
 * sample notes (ochre left rule), the chart, and a footer that is always the home of "Filters
 * applied", the numbers as a table and the Source (request, mart, SQL). <details> elements work
 * with the keyboard and without JavaScript; an open one spans the panel under the footer.
 */
export function ChartFrame({
  chartId,
  alsoChartIds = [],
  title,
  subtitle,
  requests,
  scope,
  filtersApplied,
  notes = [],
  table,
  children,
  wide = false,
  level = 2,
}: ChartFrameProps) {
  const specs = [chartSpec(chartId), ...alsoChartIds.map(chartSpec)];
  const headingId = `${chartId}-title`;
  const Heading = level === 2 ? "h2" : "h3";
  return (
    <section
      aria-labelledby={headingId}
      data-chart={chartId}
      className={`flex min-w-0 flex-col gap-4 rounded-panel border border-rule bg-surface p-4 sm:p-5 ${wide ? "lg:col-span-2" : ""}`}
    >
      <div>
        <Heading id={headingId} className="text-lg font-semibold text-ink">
          {title}
        </Heading>
        {subtitle && <p className="text-sm text-ink-secondary">{subtitle}</p>}
      </div>
      {notes.length > 0 && (
        <ul className="flex flex-col gap-1.5 text-sm text-caution-text">
          {notes.map((note) => (
            <li key={note} className="border-l-2 border-caution pl-3">
              {note}
            </li>
          ))}
        </ul>
      )}
      <div className="min-w-0">{children}</div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-rule pt-3">
        <p className="min-w-0 flex-1 basis-64 text-xs text-ink-muted">
          Filters applied: {filtersApplied.join(" · ")}
        </p>
        {table && table.rows.length > 0 && (
          <details className="group open:order-last open:basis-full">
            <summary className={TOGGLE}>Show the numbers as a table</summary>
            <div className="mt-3">
              <DataTable caption={title} table={table} />
            </div>
          </details>
        )}
        <details className="open:order-last open:basis-full">
          <summary className={TOGGLE}>Source</summary>
          <dl className="mt-3 grid gap-x-4 gap-y-2 rounded-control bg-sunken p-3 text-xs text-ink-secondary sm:grid-cols-[8rem_1fr]">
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
            {scope && (
              <>
                <dt className="font-semibold text-ink">Scope</dt>
                <dd>{describeScope(scope)}</dd>
              </>
            )}
            {specs.map((spec) => (
              <Fragment key={spec.id}>
                <dt className="font-semibold text-ink">Mart</dt>
                <dd>
                  <code className="text-ink">{spec.mart}</code>
                  {specs.length > 1 && <span> ({spec.id})</span>}
                </dd>
                <dt className="font-semibold text-ink">In the web app</dt>
                <dd>{spec.web}</dd>
                <dt className="font-semibold text-ink">Equivalent SQL</dt>
                <dd className="min-w-0">
                  <pre className="overflow-x-auto whitespace-pre-wrap break-words text-ink">
                    {spec.sql}
                  </pre>
                </dd>
              </Fragment>
            ))}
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
