/**
 * Delivery and review summary rows → chart data. Every rate and average is the API's; this only
 * picks the right n, formats, sorts and marks small samples.
 */

import type { Datum } from "@/components/charts/value-format";
import type { DeliverySummary, ReviewSummary } from "@/lib/api/types";
import { formatMonth } from "@/lib/format/dates";
import { stateLabel } from "@/lib/filters";
import {
  formatDays,
  formatN,
  formatPercent,
  formatScore,
  isSmallSample,
} from "@/lib/format/numbers";

export type GroupKind = "month" | "state" | "route";

/** "2018-06-01" → "Jun 2018"; "SP" → "São Paulo (SP)"; "SP>RJ" → "SP → RJ". */
export function groupLabel(kind: GroupKind, group: string | null): string {
  if (group === null) return "Unknown";
  if (kind === "month") return formatMonth(group);
  if (kind === "route") return group.replace(">", " → ");
  return stateLabel(group);
}

/** The late rate and delivery days rest on delivered orders. */
export const deliveredN = (row: DeliverySummary): string =>
  formatN(row.delivered_orders, "delivered order");

export function lateRateDatum(row: DeliverySummary, kind: GroupKind): Datum {
  return {
    label: groupLabel(kind, row.group),
    value: row.late_rate,
    display: formatPercent(row.late_rate),
    nText: deliveredN(row),
    small: isSmallSample(row.delivered_orders),
  };
}

export const reviewsN = (row: ReviewSummary): string => formatN(row.reviews, "review");

export function scoreDatum(row: ReviewSummary, kind: GroupKind): Datum {
  return {
    label: groupLabel(kind, row.group),
    value: row.avg_score,
    display: formatScore(row.avg_score),
    nText: reviewsN(row),
    small: isSmallSample(row.reviews),
  };
}

function nullsLast(direction: 1 | -1) {
  return (a: Datum, b: Datum): number => {
    if (a.value === null || b.value === null)
      return (a.value === null ? 1 : 0) - (b.value === null ? 1 : 0);
    return direction * (a.value - b.value);
  };
}

/** Highest first; rows with no rate (n = 0) last. */
export function byValueDescending(data: Datum[]): Datum[] {
  return [...data].sort(nullsLast(-1));
}

/** Lowest first; rows with no value last. */
export function byValueAscending(data: Datum[]): Datum[] {
  return [...data].sort(nullsLast(1));
}

/** Routes worth comparing: at least `minimum` delivered orders, the worst `top` by late rate. */
export function worstRoutes(
  rows: DeliverySummary[],
  minimum: number,
  top: number,
): DeliverySummary[] {
  return rows
    .filter((r) => r.delivered_orders >= minimum && r.late_rate !== null)
    .sort(
      (a, b) =>
        (b.late_rate ?? 0) - (a.late_rate ?? 0) || (a.group ?? "").localeCompare(b.group ?? ""),
    )
    .slice(0, top);
}

/** −12.1 → "12.1 days early"; 3 → "3.0 days late"; null → "No data". */
export function formatVsEstimate(days: number | null): string {
  if (days === null || !Number.isFinite(days)) return "No data";
  if (days === 0) return "On the estimated day";
  return `${formatDays(Math.abs(days))} ${days < 0 ? "early" : "late"}`;
}

/** Review counts by score, with each score's share of all reviews. */
export function scoreDistribution(row: ReviewSummary): Datum[] {
  return ["1", "2", "3", "4", "5"].map((score) => {
    const count = row.score_counts[score] ?? 0;
    const share = row.reviews > 0 ? count / row.reviews : null;
    return {
      label: `${score} star${score === "1" ? "" : "s"}`,
      value: count,
      display: `${formatPercent(share, 1)}`,
      nText: formatN(count, "review"),
    };
  });
}
