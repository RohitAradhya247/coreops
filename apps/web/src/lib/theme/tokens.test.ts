import { describe, expect, it } from "vitest";

import {
  CONTRAST_PAIRS,
  DARK,
  LIGHT,
  RAMPS,
  chartColorsFor,
  parseThemeChoice,
  tokenStylesheet,
  type ThemeName,
} from "./tokens";

/** WCAG 2.x relative luminance and contrast ratio. */
function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const v = parseInt(hex.slice(i, i + 2), 16) / 255;
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const THEMES: [ThemeName, typeof LIGHT][] = [
  ["light", LIGHT],
  ["dark", DARK],
];

describe("contrast", () => {
  it("knows black on white is 21:1", () => {
    expect(contrast("#000000", "#FFFFFF")).toBeCloseTo(21, 5);
  });

  for (const [name, tokens] of THEMES) {
    it.each(CONTRAST_PAIRS.map(([fg, bg, min]) => [fg, bg, min] as const))(
      `${name}: %s on %s is at least %s:1`,
      (fg, bg, min) => {
        expect(contrast(tokens[fg], tokens[bg])).toBeGreaterThanOrEqual(min);
      },
    );
  }
});

describe("sequential ramps", () => {
  for (const [name, tokens] of THEMES) {
    for (const ramp of ["sequential", "negative"] as const) {
      it(`${name} ${ramp}: 6 or 7 steps, low end at least 2:1 against the panel surface`, () => {
        const steps = RAMPS[name][ramp];
        expect([6, 7]).toContain(steps.length);
        expect(contrast(steps[0], tokens.surface)).toBeGreaterThanOrEqual(2);
      });

      it(`${name} ${ramp}: contrast with the surface grows step by step`, () => {
        const ratios = RAMPS[name][ramp].map((s) => contrast(s, tokens.surface));
        for (let i = 1; i < ratios.length; i++) expect(ratios[i]).toBeGreaterThan(ratios[i - 1]);
      });
    }
  }
});

/** OKLCH lightness and chroma, to check the dark ramps end bright and saturated. */
function oklch(hex: string): { l: number; c: number } {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const v = parseInt(hex.slice(i, i + 2), 16) / 255;
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  const L = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s;
  const a = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s;
  const bb = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
  return { l: L, c: Math.hypot(a, bb) };
}

describe("dark ramps", () => {
  for (const ramp of ["sequential", "negative"] as const) {
    it(`${ramp}: the highest value is a bright, saturated colour, not near-white`, () => {
      const top = oklch(RAMPS.dark[ramp].at(-1)!);
      expect(top.c).toBeGreaterThan(0.1);
      expect(top.l).toBeLessThan(0.85);
    });
  }
});

describe("tokenStylesheet", () => {
  const css = tokenStylesheet();

  it("puts light on :root and dark under data-theme and the system preference", () => {
    expect(css).toContain(`--co-paper:${LIGHT.paper}`);
    expect(css).toMatch(/:root\[data-theme=dark\]\{[^}]*--co-paper:#0C1922/);
    expect(css).toMatch(
      /@media \(prefers-color-scheme: dark\)\{:root:not\(\[data-theme=light\]\)\{[^}]*--co-paper:#0C1922/,
    );
  });

  it("emits the type scale, radius and motion tokens", () => {
    expect(css).toContain("--co-text-base:0.875rem");
    expect(css).toContain("--co-radius-panel:0.5rem");
    expect(css).toContain("--co-motion-base:200ms");
  });

  it("can't close the style element", () => {
    expect(css).not.toMatch(/<\/?style/i);
  });
});

describe("chart colours", () => {
  it("differ between themes, so a theme change repaints the charts", () => {
    expect(chartColorsFor("light").series).not.toBe(chartColorsFor("dark").series);
    expect(chartColorsFor("dark").sequential).toEqual(RAMPS.dark.sequential);
  });
});

describe("parseThemeChoice", () => {
  it("accepts light and dark and treats anything else as system", () => {
    expect(parseThemeChoice("light")).toBe("light");
    expect(parseThemeChoice("dark")).toBe("dark");
    expect(parseThemeChoice("blue")).toBe("system");
    expect(parseThemeChoice(undefined)).toBe("system");
  });
});
