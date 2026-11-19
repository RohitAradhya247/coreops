import { describe, expect, it } from "vitest";

import type { ChatAnswer } from "@/lib/api/types";

import { documentBlocks, formatCell, paragraphs, roundDecimal, tableFor } from "./format";

function answer(overrides: Partial<ChatAnswer> = {}): ChatAnswer {
  return {
    request_id: "00000000-0000-0000-0000-000000000001",
    conversation_id: "00000000-0000-0000-0000-000000000002",
    status: "answered",
    route: "sql",
    answer: "",
    columns: [],
    rows: [],
    truncated: false,
    n_columns: [],
    rules_applied: [],
    filters_applied: [],
    sources: [],
    warnings: [],
    views: [],
    test_mode: false,
    ...overrides,
  } as ChatAnswer;
}

describe("roundDecimal", () => {
  it.each([
    ["137.6247266129782593", 2, "137.62"],
    ["137.625", 2, "137.63"],
    ["-0.004", 2, "0.00"],
    ["-2.005", 2, "-2.01"],
    ["13312577.43", 2, "13312577.43"],
    ["7", 2, "7.00"],
    ["0.9999", 2, "1.00"],
    ["abc", 2, "abc"],
  ])("%s to %i places is %s", (value, places, expected) => {
    expect(roundDecimal(value, places)).toBe(expected);
  });
});

describe("formatCell", () => {
  it("formats by kind, exactly for money and never 0 for null", () => {
    expect(formatCell("13312577.43", "money")).toBe("BRL 13,312,577.43");
    expect(formatCell("137.6247266129782593", "money")).toBe("BRL 137.62");
    expect(formatCell("0.0707", "rate")).toBe("7.07%");
    expect(formatCell(83852, "count")).toBe("83,852");
    expect(formatCell("2018-07-01", "date")).toBe("1 Jul 2018");
    expect(formatCell(null, "count")).toBe("No data");
    expect(formatCell("<img src=x onerror=alert(1)>", "text")).toBe("<img src=x onerror=alert(1)>");
  });
});

describe("tableFor", () => {
  it("labels small samples on rates", () => {
    const table = tableFor(
      answer({
        columns: [
          { name: "customer_state", kind: "text" },
          { name: "late_rate", kind: "rate" },
          { name: "n", kind: "count" },
        ],
        n_columns: ["n"],
        rows: [
          ["SP", "0.05", 40860],
          ["RR", "0.25", 8],
        ],
      }),
    );
    expect(table.rows.map((r) => r["1"])).toEqual(["5.00%", "25.00% (small sample)"]);
    expect(table.columns.map((c) => c.numeric)).toEqual([false, true, true]);
  });
});

describe("plain text", () => {
  it("splits paragraphs and keeps text as text", () => {
    expect(paragraphs("One.\n\nTwo <b>x</b>.\n")).toEqual(["One.", "Two <b>x</b>."]);
  });

  it("turns document markdown into paragraphs and lists without links", () => {
    expect(documentBlocks("A **bold** line.\n\n- one\n- two\n\n1. first\n2. second")).toEqual([
      { kind: "paragraph", text: "A bold line." },
      { kind: "list", ordered: false, items: ["one", "two"] },
      { kind: "list", ordered: true, items: ["first", "second"] },
    ]);
  });
});
