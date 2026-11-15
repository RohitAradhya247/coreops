/**
 * Dashboard filters, kept in the URL so a view can be bookmarked or shared
 * (docs/plans/phase-3.md, section 4). Parsed on the server from searchParams; anything invalid
 * falls back to its default and is reported, never passed to the API.
 */

import { addDays, formatDay, isIsoDay } from "@/lib/format/dates";

export const STATES = [
  ["AC", "Acre"],
  ["AL", "Alagoas"],
  ["AM", "Amazonas"],
  ["AP", "Amapá"],
  ["BA", "Bahia"],
  ["CE", "Ceará"],
  ["DF", "Distrito Federal"],
  ["ES", "Espírito Santo"],
  ["GO", "Goiás"],
  ["MA", "Maranhão"],
  ["MG", "Minas Gerais"],
  ["MS", "Mato Grosso do Sul"],
  ["MT", "Mato Grosso"],
  ["PA", "Pará"],
  ["PB", "Paraíba"],
  ["PE", "Pernambuco"],
  ["PI", "Piauí"],
  ["PR", "Paraná"],
  ["RJ", "Rio de Janeiro"],
  ["RN", "Rio Grande do Norte"],
  ["RO", "Rondônia"],
  ["RR", "Roraima"],
  ["RS", "Rio Grande do Sul"],
  ["SC", "Santa Catarina"],
  ["SE", "Sergipe"],
  ["SP", "São Paulo"],
  ["TO", "Tocantins"],
] as const;

export type StateCode = (typeof STATES)[number][0];
const STATE_NAMES = new Map<string, string>(STATES);

export function isStateCode(value: string): value is StateCode {
  return STATE_NAMES.has(value);
}

export function stateLabel(code: string): string {
  const name = STATE_NAMES.get(code);
  return name ? `${name} (${code})` : code;
}

/** "health_beauty" → "Health beauty". */
export function categoryLabel(category: string): string {
  const words = category.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

const CATEGORY = /^[a-z0-9_]{1,100}$/;

export type Grain = "day" | "week" | "month";
const GRAINS: readonly Grain[] = ["day", "week", "month"];

export const SELLER_SORTS = [
  "-gmv_brl",
  "-late_rate",
  "late_rate",
  "-avg_review_score",
  "avg_review_score",
] as const;
export type SellerSort = (typeof SELLER_SORTS)[number];

export const DEFAULT_MIN_ORDERS = 30;
const MAX_PAGE = 1000;

/** The core window from /v1/meta/as-of: dates outside it can't be chosen. */
export interface DateBounds {
  start: string;
  end: string;
}

export interface DateRange {
  from: string;
  to: string;
}

export interface SalesFilters extends DateRange {
  state: StateCode | null;
  category: string | null;
  grain: Grain;
}

export interface DeliveryFilters extends DateRange {
  state: StateCode | null;
  sellerState: StateCode | null;
}

export interface SatisfactionFilters extends DateRange {
  state: StateCode | null;
}

export interface SellerFilters {
  sellerState: StateCode | null;
  minOrders: number;
  sort: SellerSort;
  page: number;
}

export type SearchParams = Record<string, string | string[] | undefined>;

export interface Parsed<T> {
  filters: T;
  /** "state=XX" for each value that was ignored. */
  ignored: string[];
}

function one(params: SearchParams, key: string): string | null {
  const value = params[key];
  const text = Array.isArray(value) ? value[0] : value;
  return text === undefined || text === "" ? null : text;
}

class Reader {
  readonly ignored: string[] = [];
  constructor(private readonly params: SearchParams) {}

  value<T>(key: string, accept: (raw: string) => T | null, fallback: T): T {
    const raw = one(this.params, key);
    if (raw === null) return fallback;
    const parsed = accept(raw);
    if (parsed === null) {
      this.ignored.push(`${key}=${raw}`);
      return fallback;
    }
    return parsed;
  }

  dateRange(bounds: DateBounds): DateRange {
    const inBounds = (raw: string) =>
      isIsoDay(raw) && raw >= bounds.start && raw <= bounds.end ? raw : null;
    const from = this.value("from", inBounds, bounds.start);
    const to = this.value("to", inBounds, bounds.end);
    if (from > to) {
      this.ignored.push(`from=${from}`, `to=${to}`);
      return { from: bounds.start, to: bounds.end };
    }
    return { from, to };
  }

  state(key: string): StateCode | null {
    return this.value<StateCode | null>(key, (raw) => (isStateCode(raw) ? raw : null), null);
  }
}

export function parseSalesFilters(
  params: SearchParams,
  bounds: DateBounds,
  categories: readonly string[] | null,
): Parsed<SalesFilters> {
  const r = new Reader(params);
  const range = r.dateRange(bounds);
  const known = (raw: string) =>
    CATEGORY.test(raw) && (categories === null || categories.includes(raw)) ? raw : null;
  const filters: SalesFilters = {
    ...range,
    state: r.state("state"),
    category: r.value<string | null>("category", known, null),
    grain: r.value<Grain>(
      "grain",
      (raw) => (GRAINS.includes(raw as Grain) ? (raw as Grain) : null),
      "month",
    ),
  };
  return { filters, ignored: r.ignored };
}

export function parseDeliveryFilters(
  params: SearchParams,
  bounds: DateBounds,
): Parsed<DeliveryFilters> {
  const r = new Reader(params);
  const filters = {
    ...r.dateRange(bounds),
    state: r.state("state"),
    sellerState: r.state("seller_state"),
  };
  return { filters, ignored: r.ignored };
}

export function parseSatisfactionFilters(
  params: SearchParams,
  bounds: DateBounds,
): Parsed<SatisfactionFilters> {
  const r = new Reader(params);
  const filters = { ...r.dateRange(bounds), state: r.state("state") };
  return { filters, ignored: r.ignored };
}

function wholeNumber(min: number, max: number) {
  return (raw: string) => {
    if (!/^\d{1,7}$/.test(raw)) return null;
    const n = Number(raw);
    return n >= min && n <= max ? n : null;
  };
}

export function parseSellerFilters(params: SearchParams): Parsed<SellerFilters> {
  const r = new Reader(params);
  const filters: SellerFilters = {
    sellerState: r.state("seller_state"),
    minOrders: r.value("min_orders", wholeNumber(0, 100_000), DEFAULT_MIN_ORDERS),
    sort: r.value<SellerSort>(
      "sort",
      (raw) => (SELLER_SORTS.includes(raw as SellerSort) ? (raw as SellerSort) : null),
      "-gmv_brl",
    ),
    page: r.value("page", wholeNumber(1, MAX_PAGE), 1),
  };
  return { filters, ignored: r.ignored };
}

/** Back to a query string, leaving out values equal to their defaults (shorter shared URLs). */
export function toQuery(
  values: Record<string, string | number | null>,
  defaults: Record<string, string | number | null>,
): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== null && value !== defaults[key]) params.set(key, String(value));
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}

export function salesQuery(f: SalesFilters, bounds: DateBounds): string {
  return toQuery(
    { from: f.from, to: f.to, state: f.state, category: f.category, grain: f.grain },
    { from: bounds.start, to: bounds.end, grain: "month" },
  );
}

/** Date presets for the filter bar, all inside the core window. */
export function datePresets(bounds: DateBounds): { label: string; from: string; to: string }[] {
  const candidates = [
    { label: "Whole core window", from: bounds.start, to: bounds.end },
    { label: "2017", from: "2017-01-01", to: "2017-12-31" },
    { label: "2018 to date", from: "2018-01-01", to: bounds.end },
    { label: "Last 90 days", from: addDays(bounds.end, -89), to: bounds.end },
  ];
  return candidates.filter((p) => p.from >= bounds.start && p.to <= bounds.end && p.from <= p.to);
}

/** "Orders placed 1 Jan 2017 to 19 Aug 2018" and friends, for each chart's footer. */
export function describeRange(range: DateRange): string {
  return `Orders placed ${formatDay(range.from)} to ${formatDay(range.to)}`;
}
