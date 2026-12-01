import { describe, expect, it } from "vitest";

import { change, overviewPeriods, periodsEndingOn, salesTotals } from "./overview";

describe("periods", () => {
  it("are two back-to-back 90-day spans", () => {
    expect(periodsEndingOn("2018-08-19", "2017-01-01")).toEqual({
      current: { from: "2018-05-22", to: "2018-08-19" },
      previous: { from: "2018-02-21", to: "2018-05-21" },
    });
  });

  it("end on the as-of date for sales and on the maturity cut-off for outcomes", () => {
    const p = overviewPeriods({
      as_of_date: "2018-08-19",
      outcome_mature_through: "2018-07-01",
      core_window_start: "2017-01-01",
    });
    expect(p.sales.current.to).toBe("2018-08-19");
    expect(p.outcome.current).toEqual({ from: "2018-04-03", to: "2018-07-01" });
    expect(p.outcome.previous).toEqual({ from: "2018-01-03", to: "2018-04-02" });
  });

  it("never start before the core window", () => {
    expect(periodsEndingOn("2017-03-01", "2017-01-01").previous.from).toBe("2017-01-01");
  });
});

describe("salesTotals", () => {
  it("sums additive fields exactly and takes AOV from the summed cents", () => {
    const t = salesTotals([
      { gmv_brl: "100.10", orders: 3, gmv_orders: 2 },
      { gmv_brl: "0.21", orders: 1, gmv_orders: 1 },
    ]);
    expect(t).toEqual({ gmv: "100.31", orders: 4, gmvOrders: 3, aov: "33.44" });
  });

  it("has no AOV without orders", () => {
    expect(salesTotals([]).aov).toBeNull();
  });
});

describe("change", () => {
  it("shows additive totals as percent change", () => {
    expect(change("percent", "110.00", "100.00", null)).toEqual({
      text: "+10.0%",
      direction: "higher",
      verdict: null,
    });
  });

  it("shows rates in percentage points from the two API figures", () => {
    expect(change("points", 0.0612, 0.0707, "down")).toEqual({
      text: "−0.95 pp",
      direction: "lower",
      verdict: "better",
    });
  });

  it("shows averages in their unit", () => {
    expect(change("difference", 4.02, 4.1, "up", " points")).toMatchObject({
      text: "−0.08 points",
      verdict: "worse",
    });
  });

  it("says no change when it rounds to zero", () => {
    expect(change("points", 0.07071, 0.07069, "down")).toMatchObject({
      text: "No change",
      direction: "same",
      verdict: null,
    });
  });

  it("has no comparison when a period has no figure or the base is zero", () => {
    expect(change("points", null, 0.05, "down").text).toBe("No comparison");
    expect(change("percent", 5, 0, null).text).toBe("No comparison");
  });
});
