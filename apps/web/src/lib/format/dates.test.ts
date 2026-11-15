import { describe, expect, it } from "vitest";

import { addDays, daysBetween, formatDay, formatMonth, isIsoDay } from "./dates";

describe("dates", () => {
  it("formats calendar days without a time zone", () => {
    expect(formatDay("2018-08-19")).toBe("19 Aug 2018");
    expect(formatDay("2017-01-01")).toBe("1 Jan 2017");
    expect(formatMonth("2018-07-01")).toBe("Jul 2018");
    expect(formatDay("not a date")).toBe("not a date");
  });

  it("validates real days only", () => {
    expect(isIsoDay("2018-02-28")).toBe(true);
    expect(isIsoDay("2018-02-30")).toBe(false);
    expect(isIsoDay("2018-2-3")).toBe(false);
  });

  it("does calendar arithmetic", () => {
    expect(addDays("2018-08-19", -89)).toBe("2018-05-22");
    expect(addDays("2016-12-31", 1)).toBe("2017-01-01");
    expect(daysBetween("2017-01-01", "2018-01-01")).toBe(365);
  });
});
