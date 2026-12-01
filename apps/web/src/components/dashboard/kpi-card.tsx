import { ArrowDownRight, ArrowRight, ArrowUpRight } from "lucide-react";
import type { ReactNode } from "react";

import type { Change } from "@/lib/overview";

import { ChartFrame } from "./chart-frame";
import type { TableData } from "./data-table";
import { Stat } from "./stat";

export interface KpiCardProps {
  chartId: string;
  alsoChartIds?: string[];
  title: string;
  /** The current period's exact value, e.g. "7.07%". */
  value: string;
  /** "n = 21,437 delivered orders" for the current period. */
  nText?: string;
  smallNow?: boolean;
  /** The previous period's value and n, as shown. */
  previous: { value: string; nText?: string; small?: boolean };
  change: Change;
  /** "Last 90 days: 22 May to 19 Aug 2018", "Against: 21 Feb to 21 May 2018", … */
  filtersApplied: string[];
  requests: string[];
  notes?: string[];
  table?: TableData | null;
  /** The sparkline, or a state when its data failed. */
  trend: ReactNode;
  /** A note about the trend line (partial months), shown beside it, not above the figure. */
  trendNote?: string | null;
}

function ChangeLine({ change }: { change: Change }) {
  const Icon =
    change.direction === "higher"
      ? ArrowUpRight
      : change.direction === "lower"
        ? ArrowDownRight
        : ArrowRight;
  const tone =
    change.verdict === "worse"
      ? "text-negative-text"
      : change.verdict === "better"
        ? "text-brand-strong"
        : "text-ink-secondary";
  const words =
    change.direction === "higher" || change.direction === "lower"
      ? `${change.text}, ${change.direction}${change.verdict ? ` (${change.verdict})` : ""}`
      : change.text;
  return (
    <dd className={`flex items-center gap-1.5 text-sm font-medium ${tone}`} data-change>
      {change.direction !== null && <Icon aria-hidden className="size-4 shrink-0" />}
      <span>{words}</span>
    </dd>
  );
}

/**
 * One Overview figure: this period's value and n, the previous period's, the change (sign,
 * arrow and words, never colour alone), a monthly sparkline, and the usual panel footer with
 * "Filters applied", the numbers as a table and the Source.
 */
export function KpiCard({
  chartId,
  alsoChartIds,
  title,
  value,
  nText,
  smallNow,
  previous,
  change,
  filtersApplied,
  requests,
  notes,
  table,
  trend,
  trendNote,
}: KpiCardProps) {
  return (
    <ChartFrame
      chartId={chartId}
      alsoChartIds={alsoChartIds}
      title={title}
      level={3}
      requests={requests}
      filtersApplied={filtersApplied}
      notes={notes}
      table={table}
    >
      <div className="@container">
        <dl className="flex flex-col gap-3 [--co-figure-size:clamp(1.5rem,10cqi,2rem)]">
          <Stat label="Last 90 days" value={value} nText={nText} small={smallNow}>
            <ChangeLine change={change} />
            <dd className="text-sm text-ink-muted">
              Previous 90 days: <span className="text-ink-secondary">{previous.value}</span>
              {previous.nText && <span> ({previous.nText})</span>}
              {previous.small && <span className="ml-2 text-caution-text">Small sample</span>}
            </dd>
          </Stat>
        </dl>
      </div>
      {trend && (
        <figure className="mt-3 flex flex-col gap-1.5">
          {trend}
          {trendNote && (
            <figcaption className="border-l-2 border-caution pl-2 text-xs text-caution-text">
              Trend line: {trendNote}
            </figcaption>
          )}
        </figure>
      )}
    </ChartFrame>
  );
}
