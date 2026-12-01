import { describe, expect, it } from "vitest";

import { classOf, quantileClasses, rampSteps } from "./classes";

describe("quantileClasses", () => {
  it("splits values into five classes at the quintiles", () => {
    const values = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];
    const classes = quantileClasses(values, 5, 7);
    expect(classes.map((c) => [c.min, c.max])).toEqual([
      [1, 3],
      [3, 5],
      [5, 7],
      [7, 9],
      [9, 11],
    ]);
    expect(classes.map((c) => c.step)).toEqual([0, 2, 3, 5, 6]);
  });

  it("separates the small states that a linear scale lumps together", () => {
    // Real shape: one state far above the rest (São Paulo's GMV).
    const values = [1076229, 307289, 301451, 130255, 128291, 106756, 97510, 66843, 62808, 55213];
    const classes = quantileClasses(values, 5, 6);
    const stepsUsed = new Set(values.map((v) => classOf(classes, v)!.step));
    expect(stepsUsed.size).toBe(5);
    // On a linear scale every state but SP would sit in the bottom third.
    expect(values.filter((v) => v / 1076229 < 1 / 3)).toHaveLength(9);
  });

  it("merges classes when values tie, and handles one value or none", () => {
    expect(quantileClasses([0, 0, 0, 0, 5], 5, 6).length).toBeLessThan(5);
    expect(quantileClasses([4], 5, 6)).toEqual([{ min: 4, max: 4, step: 5 }]);
    expect(quantileClasses([], 5, 6)).toEqual([]);
  });

  it("puts the maximum in the last class", () => {
    const classes = quantileClasses([1, 2, 3, 4, 5, 6], 5, 6);
    expect(classOf(classes, 6)).toBe(classes.at(-1));
    expect(classOf(classes, 1)).toBe(classes[0]);
  });
});

describe("rampSteps", () => {
  it("spreads classes evenly over the ramp", () => {
    expect(rampSteps(6, 5)).toEqual([0, 1, 3, 4, 5]);
    expect(rampSteps(7, 5)).toEqual([0, 2, 3, 5, 6]);
    expect(rampSteps(6, 1)).toEqual([5]);
  });
});
