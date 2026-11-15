/**
 * Turning sales rows into chart data. Pure, so it is unit-tested. The only arithmetic is exact
 * sums of money strings and integer counts (docs/dashboards/traceability.md lists each use).
 */

import type { Datum } from "@/components/charts/value-format";
import type { HeatCell } from "@/components/charts/heatmap-chart";
import type { CategoryStateSales, SalesPoint } from "@/lib/api/types";
import { formatDay, formatMonth } from "@/lib/format/dates";
import { categoryLabel, stateLabel, type Grain } from "@/lib/filters";
import {
  formatBRL,
  formatCount,
  headlineAov,
  moneyToNumber,
  sumMoney,
  toCents,
} from "@/lib/format/numbers";

export interface SalesTotals {
  gmv: string;
  items: number;
  /** null when the source has no order count (the category/state mart). */
  orders: number | null;
  gmvOrders: number | null;
  aov: string | null;
}

export function totalsFromDaily(rows: SalesPoint[]): SalesTotals {
  const { gmv, gmvOrders, aov } = headlineAov(rows);
  return {
    gmv,
    items: rows.reduce((n, r) => n + r.items, 0),
    orders: rows.reduce((n, r) => n + r.orders, 0),
    gmvOrders,
    aov,
  };
}

export function totalsFromCategoryState(rows: CategoryStateSales[]): SalesTotals {
  return {
    gmv: sumMoney(rows.map((r) => r.gmv_brl)),
    items: rows.reduce((n, r) => n + r.items, 0),
    orders: null,
    gmvOrders: null,
    aov: null,
  };
}

export function periodLabel(start: string, grain: Grain): string {
  if (grain === "month") return formatMonth(start);
  if (grain === "week") return `Week of ${formatDay(start)}`;
  return formatDay(start);
}

export function trendFromDaily(rows: SalesPoint[], grain: Grain): Datum[] {
  return rows.map((r) => ({
    label: periodLabel(r.period_start, grain),
    value: moneyToNumber(r.gmv_brl),
    display: formatBRL(r.gmv_brl),
    nText: `${formatCount(r.orders)} orders`,
  }));
}

export function trendFromCategoryState(rows: CategoryStateSales[]): Datum[] {
  return rows
    .filter((r) => r.month_start)
    .map((r) => ({
      label: formatMonth(r.month_start as string),
      value: moneyToNumber(r.gmv_brl),
      display: formatBRL(r.gmv_brl),
      nText: `${formatCount(r.items)} items`,
    }));
}

/** Rows sorted by GMV (largest first), the top `n` kept and the rest summed exactly. */
export function topWithOther(
  rows: CategoryStateSales[],
  n: number,
  label: (row: CategoryStateSales) => string,
  otherLabel: string,
): Datum[] {
  const sorted = [...rows].sort((a, b) => Number(toCents(b.gmv_brl) - toCents(a.gmv_brl)));
  const top = sorted.slice(0, n).map((r) => ({
    label: label(r),
    value: moneyToNumber(r.gmv_brl),
    display: formatBRL(r.gmv_brl),
    nText: `${formatCount(r.items)} items`,
  }));
  const rest = sorted.slice(n);
  if (rest.length === 0) return top;
  const gmv = sumMoney(rest.map((r) => r.gmv_brl));
  const items = rest.reduce((sum, r) => sum + r.items, 0);
  return [
    ...top,
    {
      label: `${otherLabel} (${rest.length})`,
      value: moneyToNumber(gmv),
      display: formatBRL(gmv),
      nText: `${formatCount(items)} items`,
    },
  ];
}

export const categoryName = (r: CategoryStateSales) => categoryLabel(r.category_en ?? "unknown");
export const stateName = (r: CategoryStateSales) => stateLabel(r.customer_state ?? "?");

export interface Heatmap {
  xLabels: string[];
  yLabels: string[];
  cells: HeatCell[];
  months: string[];
  categories: string[];
}

/** The `top` categories by GMV over all months, as a category × month grid. */
export function categoryMonthHeatmap(rows: CategoryStateSales[], top: number): Heatmap {
  const totals = new Map<string, bigint>();
  for (const r of rows) {
    const key = r.category_en ?? "unknown";
    totals.set(key, (totals.get(key) ?? BigInt(0)) + toCents(r.gmv_brl));
  }
  const categories = [...totals.entries()]
    .sort((a, b) => (b[1] > a[1] ? 1 : b[1] < a[1] ? -1 : a[0].localeCompare(b[0])))
    .slice(0, top)
    .map(([c]) => c);
  const months = [...new Set(rows.map((r) => r.month_start as string))].sort();
  const cells: HeatCell[] = rows
    .filter((r) => categories.includes(r.category_en ?? "unknown"))
    .map((r) => ({
      x: months.indexOf(r.month_start as string),
      y: categories.indexOf(r.category_en ?? "unknown"),
      value: moneyToNumber(r.gmv_brl),
      display: formatBRL(r.gmv_brl),
    }));
  return {
    xLabels: months.map(formatMonth),
    yLabels: categories.map(categoryLabel),
    cells,
    months,
    categories,
  };
}

/**
 * Orders counts every order placed; the AOV's n counts only orders with GMV. Say what the gap
 * is, so the two figures reconcile on screen.
 */
export function ordersNote(orders: number, gmvOrders: number | null): string | undefined {
  if (gmvOrders === null) return undefined;
  const other = orders - gmvOrders;
  return `All orders placed, including ${formatCount(other)} cancelled, unavailable or without items; ${formatCount(gmvOrders)} have GMV (the AOV's n).`;
}
