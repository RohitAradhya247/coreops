import { describe, expect, it } from "vitest";

import type { DeliverySummary, ReviewSummary } from "@/lib/api/types";

import {
  byValueAscending,
  byValueDescending,
  formatVsEstimate,
  groupLabel,
  lateRateDatum,
  scoreDatum,
  scoreDistribution,
  worstRoutes,
} from "./summaries";

const delivery = (
  group: string | null,
  delivered: number,
  late_rate: number | null,
): DeliverySummary => ({
  group,
  orders: delivered,
  delivered_orders: delivered,
  late_orders: 0,
  late_rate,
  avg_delivery_days: null,
  p50_delivery_days: null,
  p90_delivery_days: null,
  avg_days_vs_estimate: null,
});

// The real AC row from /v1/reviews/summary?group_by=customer_state.
const reviewAC: ReviewSummary = {
  group: "AC",
  reviews: 74,
  avg_score: 3.9864864864864864,
  share_score_1_2: 0.17567567567567569,
  share_score_5: 0.527027027027027,
  score_counts: { "1": 7, "2": 6, "3": 7, "4": 15, "5": 39 },
  avg_answer_lag_days: 3.101891891891892,
};

describe("labels", () => {
  it("names months, states and routes", () => {
    expect(groupLabel("month", "2018-06-01")).toBe("Jun 2018");
    expect(groupLabel("state", "SP")).toBe("São Paulo (SP)");
    expect(groupLabel("route", "SP>RJ")).toBe("SP → RJ");
    expect(groupLabel("state", null)).toBe("Unknown");
  });
});

describe("data with n", () => {
  it("puts the delivered-order n on the late rate and flags small samples", () => {
    expect(lateRateDatum(delivery("2018-07-01", 156, 0), "month")).toEqual({
      label: "Jul 2018",
      value: 0,
      display: "0.00%",
      nText: "n = 156 delivered orders",
      small: false,
    });
    expect(lateRateDatum(delivery("RR", 12, 0.25), "state").small).toBe(true);
    expect(lateRateDatum(delivery("AC", 0, null), "state")).toMatchObject({
      value: null,
      display: "No data",
    });
  });

  it("puts the review n on the score", () => {
    expect(scoreDatum(reviewAC, "state")).toEqual({
      label: "Acre (AC)",
      value: 3.9864864864864864,
      display: "3.99",
      nText: "n = 74 reviews",
      small: false,
    });
  });

  it("sorts with missing values last both ways", () => {
    const data = [
      lateRateDatum(delivery("A", 50, null), "route"),
      lateRateDatum(delivery("B", 50, 0.1), "route"),
      lateRateDatum(delivery("C", 50, 0.3), "route"),
    ];
    expect(byValueDescending(data).map((d) => d.label)).toEqual(["C", "B", "A"]);
    expect(byValueAscending(data).map((d) => d.label)).toEqual(["B", "C", "A"]);
  });
});

describe("routes", () => {
  it("keeps routes with enough deliveries, worst first", () => {
    const rows = [
      delivery("AM>AL", 1, 1),
      delivery("SP>RJ", 500, 0.1),
      delivery("SP>BA", 40, 0.2),
      delivery("SP>MG", 900, 0.05),
    ];
    expect(worstRoutes(rows, 30, 2).map((r) => r.group)).toEqual(["SP>BA", "SP>RJ"]);
  });
});

describe("days against the estimate", () => {
  it("says early or late", () => {
    expect(formatVsEstimate(-12.122573104994514)).toBe("12.1 days early");
    expect(formatVsEstimate(3)).toBe("3.0 days late");
    expect(formatVsEstimate(0)).toBe("On the estimated day");
    expect(formatVsEstimate(null)).toBe("No data");
  });
});

describe("scoreDistribution", () => {
  it("gives each score's count and share of all reviews", () => {
    const data = scoreDistribution(reviewAC);
    expect(data.map((d) => [d.label, d.value, d.display])).toEqual([
      ["1 star", 7, "9.5%"],
      ["2 stars", 6, "8.1%"],
      ["3 stars", 7, "9.5%"],
      ["4 stars", 15, "20.3%"],
      ["5 stars", 39, "52.7%"],
    ]);
  });
});
