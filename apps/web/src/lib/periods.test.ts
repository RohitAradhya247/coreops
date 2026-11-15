import { describe, expect, it } from "vitest";

import { describeCover, partialCover, periodBounds } from "./periods";

describe("periods", () => {
  it("knows each period's last day", () => {
    expect(periodBounds("2018-02-01", "month")).toEqual({ from: "2018-02-01", to: "2018-02-28" });
    expect(periodBounds("2018-07-30", "week")).toEqual({ from: "2018-07-30", to: "2018-08-05" });
    expect(periodBounds("2018-07-01", "day")).toEqual({ from: "2018-07-01", to: "2018-07-01" });
  });

  it("finds the part of a period inside a range", () => {
    // Jul 2018 against outcomes counted to 1 Jul 2018: one day.
    expect(partialCover("2018-07-01", "month", "2017-01-01", "2018-07-01")).toEqual({
      from: "2018-07-01",
      to: "2018-07-01",
    });
    // Aug 2018 against sales to 19 Aug.
    expect(partialCover("2018-08-01", "month", "2017-01-01", "2018-08-19")).toEqual({
      from: "2018-08-01",
      to: "2018-08-19",
    });
    // A range starting mid-month cuts the first month.
    expect(partialCover("2017-03-01", "month", "2017-03-15", "2017-12-31")?.from).toBe(
      "2017-03-15",
    );
    expect(partialCover("2018-06-01", "month", "2017-01-01", "2018-07-01")).toBeNull();
  });

  it("describes a cover", () => {
    expect(describeCover({ from: "2018-07-01", to: "2018-07-01" })).toBe("1 Jul 2018");
    expect(describeCover({ from: "2018-08-01", to: "2018-08-19" })).toBe(
      "1 Aug 2018 to 19 Aug 2018",
    );
  });
});
