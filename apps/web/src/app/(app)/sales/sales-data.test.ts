import { describe, expect, it } from "vitest";

import type { CategoryStateSales, SalesPoint } from "@/lib/api/types";

import {
  categoryMonthHeatmap,
  categoryName,
  ordersNote,
  periodLabel,
  topWithOther,
  totalsFromCategoryState,
  totalsFromDaily,
  trendFromDaily,
} from "./sales-data";

const point = (
  period_start: string,
  gmv_brl: string,
  orders: number,
  gmv_orders = orders,
): SalesPoint => ({
  period_start,
  orders,
  gmv_orders,
  items: orders + 1,
  gmv_brl,
  freight_brl: "0.00",
  aov_brl: null,
});

const cat = (
  category_en: string,
  gmv_brl: string,
  month_start: string | null = null,
): CategoryStateSales => ({
  category_en,
  customer_state: null,
  month_start,
  items: 1,
  gmv_brl,
  freight_brl: "0.00",
});

describe("totals", () => {
  it("adds money exactly and recomputes AOV from the sums", () => {
    // Real API rows for Jan and Feb 2017.
    const totals = totalsFromDaily([
      point("2017-01-01", "120098.27", 800, 787),
      point("2017-02-01", "244959.35", 1780, 1718),
    ]);
    expect(totals).toEqual({
      gmv: "365057.62",
      items: 2582,
      orders: 2580,
      gmvOrders: 2505,
      aov: "145.73",
    });
  });

  it("has no orders or AOV from the category/state mart", () => {
    expect(totalsFromCategoryState([cat("toys", "10.10"), cat("toys", "0.20")])).toEqual({
      gmv: "10.30",
      items: 2,
      orders: null,
      gmvOrders: null,
      aov: null,
    });
  });

  it("gives no AOV for an empty range", () => {
    expect(totalsFromDaily([])).toMatchObject({ gmv: "0.00", orders: 0, aov: null });
  });
});

describe("trend", () => {
  it("labels periods by grain and keeps the exact display", () => {
    expect(periodLabel("2017-01-02", "week")).toBe("Week of 2 Jan 2017");
    expect(periodLabel("2017-01-01", "month")).toBe("Jan 2017");
    expect(trendFromDaily([point("2017-01-01", "120098.27", 800)], "month")).toEqual([
      { label: "Jan 2017", value: 120098.27, display: "BRL 120,098.27", nText: "800 orders" },
    ]);
  });
});

describe("topWithOther", () => {
  it("keeps the largest and sums the rest exactly", () => {
    const data = topWithOther(
      [cat("a", "1.10"), cat("b", "5.00"), cat("c", "0.10"), cat("d", "0.20")],
      2,
      categoryName,
      "All other categories",
    );
    expect(data.map((d) => [d.label, d.display])).toEqual([
      ["B", "BRL 5.00"],
      ["A", "BRL 1.10"],
      ["All other categories (2)", "BRL 0.30"],
    ]);
  });

  it("adds no 'other' bar when everything fits", () => {
    expect(topWithOther([cat("a", "1.00")], 15, categoryName, "Other")).toHaveLength(1);
  });
});

describe("categoryMonthHeatmap", () => {
  it("keeps the top categories over the whole range, in month order", () => {
    const rows = [
      cat("toys", "10.00", "2017-02-01"),
      cat("toys", "10.00", "2017-01-01"),
      cat("bed_bath", "15.00", "2017-01-01"),
      cat("tiny", "1.00", "2017-01-01"),
    ];
    const heat = categoryMonthHeatmap(rows, 2);
    expect(heat.categories).toEqual(["toys", "bed_bath"]);
    expect(heat.months).toEqual(["2017-01-01", "2017-02-01"]);
    expect(heat.yLabels).toEqual(["Toys", "Bed bath"]);
    expect(heat.cells).toHaveLength(3);
    expect(heat.cells).toContainEqual({ x: 1, y: 0, value: 10, display: "BRL 10.00" });
  });
});

describe("ordersNote", () => {
  it("reconciles orders with the AOV's n (real core-window counts)", () => {
    // 97,891 orders = 96,731 with GMV + 1,155 cancelled or unavailable + 5 without items.
    expect(ordersNote(97891, 96731)).toBe(
      "All orders placed, including 1,160 cancelled, unavailable or without items; 96,731 have GMV (the AOV's n).",
    );
    expect(ordersNote(10, null)).toBeUndefined();
  });
});
