/**
 * Calendar periods (weeks start on Monday, as the API's date_trunc('week') does) and whether a
 * period is only partly inside a date range. One rule for every time-series chart: a period
 * cut by the range (or by the maturity cut-off) is partial, drawn hollow and named in a note.
 */

import { addDays, formatDay } from "@/lib/format/dates";

export type PeriodGrain = "day" | "week" | "month";

/** First and last day of the period that starts on `start`. */
export function periodBounds(start: string, grain: PeriodGrain): { from: string; to: string } {
  if (grain === "day") return { from: start, to: start };
  if (grain === "week") return { from: start, to: addDays(start, 6) };
  const [y, m] = start.split("-").map(Number);
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  return { from: start, to: `${start.slice(0, 7)}-${String(last).padStart(2, "0")}` };
}

/** The part of the period inside [from, to], or null if the whole period is inside. */
export function partialCover(
  start: string,
  grain: PeriodGrain,
  from: string,
  to: string,
): { from: string; to: string } | null {
  const bounds = periodBounds(start, grain);
  if (bounds.from >= from && bounds.to <= to) return null;
  return { from: bounds.from > from ? bounds.from : from, to: bounds.to < to ? bounds.to : to };
}

/** "1 Jul 2018" or "1 Jul 2018 to 19 Jul 2018". */
export function describeCover(cover: { from: string; to: string }): string {
  return cover.from === cover.to
    ? formatDay(cover.from)
    : `${formatDay(cover.from)} to ${formatDay(cover.to)}`;
}
