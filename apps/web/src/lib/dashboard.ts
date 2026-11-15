/**
 * Small pure helpers the dashboard pages share: chart footers, links that change one filter,
 * and the narrower ranges offered when a chart hits the row cap.
 */

import { formatDay } from "@/lib/format/dates";
import {
  categoryLabel,
  describeRange,
  stateLabel,
  toQuery,
  type DateBounds,
  type DateRange,
} from "@/lib/filters";
import { monthHalves, yearChunks } from "@/lib/row-cap";

export interface NarrowOption {
  label: string;
  href: string;
}

export type QueryValues = Record<string, string | number | null>;

/** A link to `path` with `values` changed, leaving out defaults. */
export function hrefWith(
  path: string,
  values: QueryValues,
  changes: QueryValues,
  defaults: QueryValues,
): string {
  return `${path}${toQuery({ ...values, ...changes }, defaults)}`;
}

export function dateDefaults(bounds: DateBounds): QueryValues {
  return { from: bounds.start, to: bounds.end };
}

/** "Filters applied" lines for charts that honour dates and a customer state. */
export function rangeAndStateLabels(range: DateRange, state: string | null): string[] {
  return [
    describeRange(range),
    state ? `Customer state: ${stateLabel(state)}` : "All customer states",
  ];
}

export function categoryFilterLabel(category: string | null): string {
  return category ? `Category: ${categoryLabel(category)}` : "All categories";
}

/** Narrower ranges for a too_many_rows chart: each half, then each calendar year. */
export function narrowOptions(
  range: DateRange,
  hrefFor: (range: DateRange) => string,
): NarrowOption[] {
  const options: NarrowOption[] = [];
  const halves = monthHalves(range);
  if (halves) {
    for (const half of halves) {
      options.push({
        label: `${formatDay(half.from)} to ${formatDay(half.to)}`,
        href: hrefFor(half),
      });
    }
  }
  const years = yearChunks(range);
  if (years.length > 1) {
    for (const year of years) options.push({ label: year.from.slice(0, 4), href: hrefFor(year) });
  }
  return options;
}
