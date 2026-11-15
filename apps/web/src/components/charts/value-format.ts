import { formatBRLCompact, formatCount } from "@/lib/format/numbers";

/** What a chart's values measure; picks the axis label format. */
export type ValueKind = "brl" | "percent" | "days" | "score" | "count";

/** Axis labels (compact for money). Tooltips and tables use the exact strings from the data. */
export function axisLabel(kind: ValueKind, value: number): string {
  switch (kind) {
    case "brl":
      return formatBRLCompact(value);
    case "percent":
      return `${Math.round(value * 1000) / 10}%`;
    case "days":
      return `${value}`;
    case "score":
      return value.toFixed(1);
    case "count":
      return formatCount(value);
  }
}

/** One plotted value: geometry from `value`, every word a reader sees from `display`/`n`. */
export interface Datum {
  label: string;
  value: number | null;
  /** Exact formatted value, e.g. "BRL 1,228,859.87" or "7.07%". */
  display: string;
  /** The denominator line, e.g. "n = 6,096 delivered orders". */
  nText?: string;
  /** Fewer than 30 cases: drawn hatched (bars) or hollow (lines) and labelled. */
  small?: boolean;
  /** The n as a number, written next to each bar ("n = 12"). */
  nCount?: number;
  /** A time period the range only partly covers, e.g. "1 Jul 2018"; drawn hollow. */
  partial?: string;
}

/** Tooltip lines every chart shares: label, value, n, and why a mark is drawn differently. */
export function tooltipLines(d: Datum): string[] {
  const lines = [d.label, d.display];
  if (d.nText) lines.push(d.nText);
  if (d.small) lines.push("Small sample (fewer than 30)");
  if (d.partial) lines.push(`Partial period: covers ${d.partial} only`);
  return lines;
}

/** The text written next to a bar: the value, then its n when it has one. */
export function barLabel(d: Datum, count: (n: number) => string): string {
  return d.nCount === undefined ? d.display : `${d.display} (n = ${count(d.nCount)})`;
}
