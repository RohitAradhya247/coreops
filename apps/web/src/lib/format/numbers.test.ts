import { describe, expect, it } from "vitest";

import {
  divideMoney,
  formatBRL,
  formatBRLCompact,
  formatCount,
  formatDays,
  formatN,
  formatPercent,
  formatScore,
  fromCents,
  isSmallSample,
  sumMoney,
  toCents,
} from "./numbers";

describe("money", () => {
  it("parses decimal strings to exact cents", () => {
    expect(toCents("13312577.43")).toBe(BigInt(1331257743));
    expect(toCents("0.5")).toBe(BigInt(50));
    expect(toCents("7")).toBe(BigInt(700));
    expect(toCents("-1.05")).toBe(BigInt(-105));
  });

  it.each(["", "1.234", "1e3", "12,50", "abc", "NaN"])("refuses %j", (value) => {
    expect(() => toCents(value)).toThrow(/Not a money amount/);
  });

  it("round-trips cents", () => {
    expect(fromCents(BigInt(1331257743))).toBe("13312577.43");
    expect(fromCents(BigInt(-5))).toBe("-0.05");
  });

  it("sums exactly where floats drift", () => {
    expect(0.1 + 0.2).not.toBe(0.3);
    expect(sumMoney(["0.10", "0.20"])).toBe("0.30");
    // Hundreds of rows still sum to the cent.
    expect(sumMoney(Array(596).fill("22337.03"))).toBe("13312869.88");
  });

  it("divides with the API's rounding (half away from zero)", () => {
    expect(divideMoney("120098.27", 787)).toBe("152.60");
    expect(divideMoney("0.05", 2)).toBe("0.03");
    expect(divideMoney("10.00", 3)).toBe("3.33");
    expect(divideMoney("1.00", 0)).toBeNull();
  });

  it("formats BRL from the string, exactly", () => {
    expect(formatBRL("13312577.43")).toBe("BRL 13,312,577.43");
    expect(formatBRL("0.5")).toBe("BRL 0.50");
    expect(formatBRL("9007199254740993.99")).toBe("BRL 9,007,199,254,740,993.99");
    expect(formatBRL("-12.30")).toBe("−BRL 12.30");
  });

  it("uses a compact form for axes only", () => {
    expect(formatBRLCompact(13312577.43)).toBe("BRL 13.3M");
    expect(formatBRLCompact(250000)).toBe("BRL 250K");
    expect(formatBRLCompact(0)).toBe("BRL 0");
  });
});

describe("rates and counts", () => {
  it("formats with n", () => {
    expect(formatPercent(0.07071983971759767)).toBe("7.07%");
    expect(formatPercent(null)).toBe("No data");
    expect(formatN(83852, "delivered order")).toBe("n = 83,852 delivered orders");
    expect(formatN(1, "review")).toBe("n = 1 review");
    expect(formatCount(1245)).toBe("1,245");
  });

  it("formats days and scores, null as No data", () => {
    expect(formatDays(13.155838858941946)).toBe("13.2 days");
    expect(formatDays(-12.12)).toBe("−12.1 days");
    expect(formatDays(null)).toBe("No data");
    expect(formatScore(4.063655126575636)).toBe("4.06");
    expect(formatScore(null)).toBe("No data");
  });

  it("flags small samples below 30", () => {
    expect(isSmallSample(29)).toBe(true);
    expect(isSmallSample(30)).toBe(false);
  });
});
