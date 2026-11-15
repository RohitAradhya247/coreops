import { describe, expect, it } from "vitest";

import type { ApiFailure, ApiResult } from "@/lib/api/failure";
import type { DateRange } from "@/lib/filters";

import { MAX_SPLIT_DEPTH, fetchMonthKeyed, monthHalves, yearChunks } from "./row-cap";

const cap = (rows: number): ApiFailure => ({
  kind: "too_many_rows",
  status: 422,
  code: "too_many_rows",
  message: `This query returns ${rows} rows`,
  requestId: null,
  retryAfterSeconds: null,
  rows,
});

/** A fake API: one row per month in the range, refused above `limit` rows. */
function fakeApi(limit: number) {
  const calls: DateRange[] = [];
  const fetchRange = async (range: DateRange): Promise<ApiResult<string[]>> => {
    calls.push(range);
    const months: string[] = [];
    for (let m = range.from.slice(0, 7); m <= range.to.slice(0, 7);) {
      months.push(m);
      const [y, mm] = m.split("-").map(Number);
      m = mm === 12 ? `${y + 1}-01` : `${y}-${String(mm + 1).padStart(2, "0")}`;
    }
    return months.length > limit
      ? { ok: false, failure: cap(months.length) }
      : { ok: true, data: months };
  };
  return { calls, fetchRange };
}

describe("yearChunks", () => {
  it("splits on calendar years, keeping the ends", () => {
    expect(yearChunks({ from: "2017-03-15", to: "2018-08-19" })).toEqual([
      { from: "2017-03-15", to: "2017-12-31" },
      { from: "2018-01-01", to: "2018-08-19" },
    ]);
    expect(yearChunks({ from: "2018-02-01", to: "2018-03-01" })).toEqual([
      { from: "2018-02-01", to: "2018-03-01" },
    ]);
  });
});

describe("monthHalves", () => {
  it("splits on a month boundary near the middle", () => {
    expect(monthHalves({ from: "2017-01-01", to: "2017-12-31" })).toEqual([
      { from: "2017-01-01", to: "2017-06-30" },
      { from: "2017-07-01", to: "2017-12-31" },
    ]);
    expect(monthHalves({ from: "2017-01-15", to: "2017-02-10" })).toEqual([
      { from: "2017-01-15", to: "2017-01-31" },
      { from: "2017-02-01", to: "2017-02-10" },
    ]);
  });

  it("can't split inside one month", () => {
    expect(monthHalves({ from: "2017-03-01", to: "2017-03-31" })).toBeNull();
  });
});

describe("fetchMonthKeyed", () => {
  const range = { from: "2017-01-01", to: "2018-08-19" };

  it("asks once when under the cap", async () => {
    const api = fakeApi(100);
    const result = await fetchMonthKeyed(range, api.fetchRange);
    expect(result.ok && result.data.rows.length).toBe(20);
    expect(api.calls).toHaveLength(1);
  });

  it("asks one year at a time up front", async () => {
    const api = fakeApi(100);
    const result = await fetchMonthKeyed(range, api.fetchRange, "years");
    expect(result.ok && result.data.ranges).toEqual(yearChunks(range));
  });

  it("splits on the cap and returns every month exactly once, in order", async () => {
    const api = fakeApi(6);
    const result = await fetchMonthKeyed(range, api.fetchRange);
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.data.rows).toHaveLength(20);
    expect(new Set(result.data.rows).size).toBe(20);
    expect(result.data.rows).toEqual([...result.data.rows].sort());
    expect(result.data.ranges.length).toBeGreaterThan(1);
  });

  it(`gives up after ${MAX_SPLIT_DEPTH} levels and returns the cap failure`, async () => {
    const api = fakeApi(0);
    const result = await fetchMonthKeyed(range, api.fetchRange);
    expect(result).toMatchObject({ ok: false, failure: { kind: "too_many_rows" } });
  });

  it("passes other failures straight through", async () => {
    const result = await fetchMonthKeyed(range, async () => ({
      ok: false,
      failure: { ...cap(0), kind: "forbidden", code: "forbidden", rows: null },
    }));
    expect(result).toMatchObject({ ok: false, failure: { kind: "forbidden" } });
  });
});
