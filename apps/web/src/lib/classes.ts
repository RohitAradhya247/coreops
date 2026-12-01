/**
 * Classed colour scales for the state maps (Rohit's review, 2026-12-01). On a linear scale São
 * Paulo's GMV is so large that every other state lands in the lightest colours; quintiles give
 * each fifth of the states its own class, so the rest can be told apart.
 */

export interface ColourClass {
  /** Inclusive lower edge. */
  min: number;
  /** Inclusive upper edge. */
  max: number;
  /** Index into the ramp. */
  step: number;
}

/** The value at quantile q (0–1) of sorted values, by linear interpolation (Excel/NumPy "linear"). */
function quantile(sorted: number[], q: number): number {
  const position = (sorted.length - 1) * q;
  const lower = Math.floor(position);
  const upper = Math.ceil(position);
  return sorted[lower] + (sorted[upper] - sorted[lower]) * (position - lower);
}

/** Ramp steps spread evenly across `classes` (e.g. 5 classes on 6 steps → 0, 1, 3, 4, 5). */
export function rampSteps(rampLength: number, classes: number): number[] {
  if (classes <= 1) return [rampLength - 1];
  return Array.from({ length: classes }, (_, i) =>
    Math.round((i * (rampLength - 1)) / (classes - 1)),
  );
}

/**
 * Up to `k` classes from the quantiles of the values: edges at the 0, 1/k, …, 1 quantiles.
 * Classes that would be empty because values tie are merged, so fewer classes can come back.
 */
export function quantileClasses(values: number[], k: number, rampLength: number): ColourClass[] {
  const sorted = values.filter(Number.isFinite).sort((a, b) => a - b);
  if (sorted.length === 0) return [];
  const edges = Array.from({ length: k + 1 }, (_, i) => quantile(sorted, i / k));
  const unique = edges.filter((e, i) => i === 0 || e > edges[i - 1]);
  if (unique.length === 1) return [{ min: unique[0], max: unique[0], step: rampLength - 1 }];
  const steps = rampSteps(rampLength, unique.length - 1);
  return unique.slice(0, -1).map((min, i) => ({ min, max: unique[i + 1], step: steps[i] }));
}

/** Which class a value falls in (the last class includes its upper edge). */
export function classOf(classes: ColourClass[], value: number): ColourClass | undefined {
  return classes.find((c, i) => value >= c.min && (value < c.max || i === classes.length - 1));
}
