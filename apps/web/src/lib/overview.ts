/**
 * The Overview page's arithmetic (docs/plans/phase-4.5.md, section 3). Pure and tested.
 *
 * Rules:
 * - Two periods of 90 days: the current one ends on the as-of date (sales) or on the maturity
 *   cut-off (delivery and review figures, so no immature order is counted), and the previous
 *   one is the 90 days before it.
 * - Additive fields (GMV, orders, GMV orders) are summed here; money in integer cents.
 * - Rates and averages come from the API for each period. This module only subtracts the two
 *   API figures; it never averages or re-derives a rate. AOV is the one documented exception,
 *   computed per period with headlineAov (the Sales page's rule, checked by make trace-check).
 */

import { addDays, formatDay } from "@/lib/format/dates";
import { headlineAov, moneyToNumber, sumMoney } from "@/lib/format/numbers";

export const PERIOD_DAYS = 90;

export interface Period {
  from: string;
  to: string;
}

export interface PeriodPair {
  current: Period;
  previous: Period;
}

/** The 90 days ending on `end`, and the 90 days before, never starting before `floor`. */
export function periodsEndingOn(end: string, floor: string): PeriodPair {
  const clamp = (day: string) => (day < floor ? floor : day);
  return {
    current: { from: clamp(addDays(end, -(PERIOD_DAYS - 1))), to: end },
    previous: {
      from: clamp(addDays(end, -(2 * PERIOD_DAYS - 1))),
      to: addDays(end, -PERIOD_DAYS),
    },
  };
}

export interface OverviewMeta {
  as_of_date: string;
  outcome_mature_through: string;
  core_window_start: string;
}

/** Sales periods end on the as-of date; delivery and review periods on the maturity cut-off. */
export function overviewPeriods(meta: OverviewMeta): { sales: PeriodPair; outcome: PeriodPair } {
  return {
    sales: periodsEndingOn(meta.as_of_date, meta.core_window_start),
    outcome: periodsEndingOn(meta.outcome_mature_through, meta.core_window_start),
  };
}

export function describePeriod(p: Period): string {
  return `${formatDay(p.from)} to ${formatDay(p.to)}`;
}

export interface SalesTotals {
  gmv: string;
  orders: number;
  gmvOrders: number;
  aov: string | null;
}

/** Sums /v1/sales/daily rows for one period (additive fields only) and the period's AOV. */
export function salesTotals(
  rows: readonly { gmv_brl: string; orders: number; gmv_orders: number }[],
): SalesTotals {
  const { gmvOrders, aov } = headlineAov(rows);
  return {
    gmv: sumMoney(rows.map((r) => r.gmv_brl)),
    orders: rows.reduce((n, r) => n + r.orders, 0),
    gmvOrders,
    aov,
  };
}

/** How the change between two periods is expressed. */
export type ChangeKind =
  /** Additive totals: percent change. */
  | "percent"
  /** Rates (0–1): difference in percentage points. */
  | "points"
  /** Averages in a unit (days, score points): the difference in that unit. */
  | "difference";

/** Which direction is good, when one is. Never shown by colour alone. */
export type GoodDirection = "up" | "down" | null;

export interface Change {
  /** "+12.4%", "−0.83 pp", "+0.12 days"; "No change"; or "No comparison" when a side is missing. */
  text: string;
  direction: "higher" | "lower" | "same" | null;
  verdict: "better" | "worse" | null;
}

const MINUS = "−";

function signed(value: number, digits: number, unit: string): string {
  const rounded = Number(value.toFixed(digits));
  if (rounded === 0) return `0${unit}`;
  return `${rounded > 0 ? "+" : MINUS}${Math.abs(rounded).toFixed(digits)}${unit}`;
}

export function change(
  kind: ChangeKind,
  current: number | string | null,
  previous: number | string | null,
  good: GoodDirection,
  unit = "",
): Change {
  const toNumber = (v: number | string | null) =>
    v === null ? null : typeof v === "string" ? moneyToNumber(v) : v;
  const c = toNumber(current);
  const p = toNumber(previous);
  if (c === null || p === null || (kind === "percent" && p === 0)) {
    return { text: "No comparison", direction: null, verdict: null };
  }
  const delta =
    kind === "percent" ? ((c - p) / p) * 100 : kind === "points" ? (c - p) * 100 : c - p;
  // Rates show two decimals on screen (7.07%), so their change does too.
  const digits = kind === "percent" ? 1 : 2;
  const suffix = kind === "percent" ? "%" : kind === "points" ? " pp" : unit;
  const text = signed(delta, digits, suffix);
  const rounded = Number(delta.toFixed(digits));
  const direction = rounded === 0 ? "same" : rounded > 0 ? "higher" : "lower";
  const verdict =
    good === null || direction === "same"
      ? null
      : (direction === "higher") === (good === "up")
        ? "better"
        : "worse";
  return { text: rounded === 0 ? "No change" : text, direction, verdict };
}
