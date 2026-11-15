/**
 * The API caps unpaged results at 1,000 rows (422 too_many_rows). Charts whose rows are keyed by
 * month can ask for narrower ranges instead of failing (docs/plans/phase-3.md, section 5):
 *  - category × month asks one calendar year per call up front (2017 is 715 rows, 2018 530);
 *  - any month-keyed request that still hits the cap is split in two at a month boundary and
 *    retried, at most three levels deep.
 * Splits fall on month boundaries, so no month is ever divided between two requests and the
 * joined rows are exactly what one request would have returned.
 */

import type { ApiResult } from "@/lib/api/failure";
import { addDays } from "@/lib/format/dates";
import type { DateRange } from "@/lib/filters";

export const MAX_SPLIT_DEPTH = 3;

/** One range per calendar year the range touches. */
export function yearChunks(range: DateRange): DateRange[] {
  const chunks: DateRange[] = [];
  for (let year = Number(range.from.slice(0, 4)); year <= Number(range.to.slice(0, 4)); year++) {
    const from = `${year}-01-01` > range.from ? `${year}-01-01` : range.from;
    const to = `${year}-12-31` < range.to ? `${year}-12-31` : range.to;
    chunks.push({ from, to });
  }
  return chunks;
}

function nextMonthStart(day: string): string {
  const [y, m] = day.split("-").map(Number);
  return m === 12 ? `${y + 1}-01-01` : `${y}-${String(m + 1).padStart(2, "0")}-01`;
}

/** Split at the month boundary nearest the middle; null if the range is within one month. */
export function monthHalves(range: DateRange): [DateRange, DateRange] | null {
  const boundaries: string[] = [];
  for (let b = nextMonthStart(range.from); b <= range.to; b = nextMonthStart(b)) boundaries.push(b);
  if (boundaries.length === 0) return null;
  const middle = boundaries[Math.floor((boundaries.length - 1) / 2)];
  return [
    { from: range.from, to: addDays(middle, -1) },
    { from: middle, to: range.to },
  ];
}

export interface ChunkedRows<Row> {
  rows: Row[];
  /** Every range that was requested, in order, for the Source panel. */
  ranges: DateRange[];
}

type Fetcher<Row> = (range: DateRange) => Promise<ApiResult<Row[]>>;

async function fetchSplitting<Row>(
  range: DateRange,
  fetchRange: Fetcher<Row>,
  depth: number,
): Promise<ApiResult<ChunkedRows<Row>>> {
  const result = await fetchRange(range);
  if (result.ok) return { ok: true, data: { rows: result.data, ranges: [range] } };
  const halves = depth < MAX_SPLIT_DEPTH ? monthHalves(range) : null;
  if (result.failure.kind !== "too_many_rows" || halves === null) return result;
  const parts = [];
  for (const half of halves) {
    const part = await fetchSplitting(half, fetchRange, depth + 1);
    if (!part.ok) return part;
    parts.push(part.data);
  }
  return {
    ok: true,
    data: { rows: parts.flatMap((p) => p.rows), ranges: parts.flatMap((p) => p.ranges) },
  };
}

/**
 * Fetch month-keyed rows for `range`: start from `initial` chunks (the whole range, or one per
 * year), and split any chunk that hits the row cap. Returns the first failure that isn't the
 * cap, or the cap failure once splitting can go no further.
 */
export async function fetchMonthKeyed<Row>(
  range: DateRange,
  fetchRange: Fetcher<Row>,
  initial: "whole" | "years" = "whole",
): Promise<ApiResult<ChunkedRows<Row>>> {
  const chunks = initial === "years" ? yearChunks(range) : [range];
  const results = await Promise.all(chunks.map((c) => fetchSplitting(c, fetchRange, 0)));
  const failed = results.find((r) => !r.ok);
  if (failed) return failed;
  const parts = results.map((r) => (r as { ok: true; data: ChunkedRows<Row> }).data);
  return {
    ok: true,
    data: { rows: parts.flatMap((p) => p.rows), ranges: parts.flatMap((p) => p.ranges) },
  };
}
