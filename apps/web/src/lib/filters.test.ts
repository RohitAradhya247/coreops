import { describe, expect, it } from "vitest";

import {
  datePresets,
  describeRange,
  parseDeliveryFilters,
  parseSalesFilters,
  parseSatisfactionFilters,
  parseSellerFilters,
  salesQuery,
} from "./filters";

const bounds = { start: "2017-01-01", end: "2018-08-19" };
const categories = ["health_beauty", "toys"];

describe("parseSalesFilters", () => {
  it("defaults to the whole core window, monthly", () => {
    expect(parseSalesFilters({}, bounds, categories)).toEqual({
      filters: {
        from: "2017-01-01",
        to: "2018-08-19",
        state: null,
        category: null,
        grain: "month",
      },
      ignored: [],
    });
  });

  it("reads valid values", () => {
    const { filters, ignored } = parseSalesFilters(
      { from: "2017-03-01", to: "2017-06-30", state: "SP", category: "toys", grain: "week" },
      bounds,
      categories,
    );
    expect(filters).toEqual({
      from: "2017-03-01",
      to: "2017-06-30",
      state: "SP",
      category: "toys",
      grain: "week",
    });
    expect(ignored).toEqual([]);
  });

  it("ignores invalid values and says which", () => {
    const { filters, ignored } = parseSalesFilters(
      {
        from: "2016-10-01",
        to: "2018-02-30",
        state: "XX",
        category: "Robots; DROP",
        grain: "hour",
      },
      bounds,
      categories,
    );
    expect(filters).toEqual({
      from: "2017-01-01",
      to: "2018-08-19",
      state: null,
      category: null,
      grain: "month",
    });
    expect(ignored).toEqual([
      "from=2016-10-01",
      "to=2018-02-30",
      "state=XX",
      "category=Robots; DROP",
      "grain=hour",
    ]);
  });

  it("resets a backwards range", () => {
    const { filters, ignored } = parseSalesFilters(
      { from: "2018-01-01", to: "2017-01-01" },
      bounds,
      null,
    );
    expect([filters.from, filters.to]).toEqual(["2017-01-01", "2018-08-19"]);
    expect(ignored).toEqual(["from=2018-01-01", "to=2017-01-01"]);
  });

  it("accepts any well-formed category when the list is unavailable", () => {
    expect(parseSalesFilters({ category: "toys" }, bounds, null).filters.category).toBe("toys");
    expect(parseSalesFilters({ category: "unknown_cat" }, bounds, categories).ignored).toEqual([
      "category=unknown_cat",
    ]);
  });

  it("uses the first of repeated keys", () => {
    expect(parseSalesFilters({ state: ["RJ", "SP"] }, bounds, null).filters.state).toBe("RJ");
  });

  it("round-trips through the URL, leaving defaults out", () => {
    const { filters } = parseSalesFilters({ state: "SP", grain: "month" }, bounds, null);
    expect(salesQuery(filters, bounds)).toBe("?state=SP");
    const query = new URLSearchParams("?from=2017-02-01&to=2017-03-01&category=toys&grain=day");
    const again = parseSalesFilters(Object.fromEntries(query), bounds, categories).filters;
    expect(salesQuery(again, bounds)).toBe(
      "?from=2017-02-01&to=2017-03-01&category=toys&grain=day",
    );
  });
});

describe("other pages", () => {
  it("delivery reads customer and seller state", () => {
    expect(parseDeliveryFilters({ state: "SP", seller_state: "RJ" }, bounds).filters).toMatchObject(
      {
        state: "SP",
        sellerState: "RJ",
      },
    );
  });

  it("satisfaction has no category or seller state", () => {
    expect(
      parseSatisfactionFilters({ category: "toys", seller_state: "RJ" }, bounds).filters,
    ).toEqual({
      from: "2017-01-01",
      to: "2018-08-19",
      state: null,
    });
  });

  it("sellers: defaults, valid values, refused values", () => {
    expect(parseSellerFilters({}).filters).toEqual({
      sellerState: null,
      minOrders: 30,
      sort: "-gmv_brl",
      page: 1,
    });
    expect(
      parseSellerFilters({ seller_state: "SP", min_orders: "5", sort: "-late_rate", page: "3" })
        .filters,
    ).toEqual({
      sellerState: "SP",
      minOrders: 5,
      sort: "-late_rate",
      page: 3,
    });
    expect(parseSellerFilters({ min_orders: "-1", sort: "seller_id", page: "0" }).ignored).toEqual([
      "min_orders=-1",
      "sort=seller_id",
      "page=0",
    ]);
  });
});

describe("presets and labels", () => {
  it("offers presets inside the window", () => {
    expect(datePresets(bounds)).toEqual([
      { label: "Whole core window", from: "2017-01-01", to: "2018-08-19" },
      { label: "2017", from: "2017-01-01", to: "2017-12-31" },
      { label: "2018 to date", from: "2018-01-01", to: "2018-08-19" },
      { label: "Last 90 days", from: "2018-05-22", to: "2018-08-19" },
    ]);
  });

  it("describes a range", () => {
    expect(describeRange({ from: "2017-01-01", to: "2018-08-19" })).toBe(
      "Orders placed 1 Jan 2017 to 19 Aug 2018",
    );
  });
});
