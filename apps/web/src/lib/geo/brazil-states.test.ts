import { describe, expect, it } from "vitest";

import { STATES } from "@/lib/filters";

import shapes from "./brazil-states.json";

const codes = shapes.features.map((f) => f.properties.code);

describe("brazil-states.json", () => {
  it("has exactly 27 features", () => {
    expect(shapes.features).toHaveLength(27);
  });

  it("has each UF code once, and they are the 27 the marts and filters use, DF included", () => {
    expect(new Set(codes).size).toBe(27);
    expect([...codes].sort()).toEqual(STATES.map(([code]) => code).sort());
    expect(codes).toContain("DF");
  });

  it("gives every state in the data a shape", () => {
    for (const [code] of STATES) expect(codes, code).toContain(code);
  });

  it("has polygon geometry for every state", () => {
    for (const f of shapes.features) {
      expect(["Polygon", "MultiPolygon"]).toContain(f.geometry.type);
    }
  });
});
