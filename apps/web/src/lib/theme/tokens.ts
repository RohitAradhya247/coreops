/**
 * Design tokens: the ONE place colours, type, spacing, radius, elevation and motion are defined
 * (docs/plans/phase-4.5.md, section 1).
 *
 * - The root layout renders tokenStylesheet() as one nonce'd <style>: light values on :root,
 *   dark values under [data-theme=dark] and under prefers-color-scheme: dark unless the user
 *   picked light. globals.css maps Tailwind and shadcn variables onto these --co-* names.
 * - Chart code reads colours through useChartTheme() (components/charts/use-chart-theme.ts),
 *   which reads the live CSS variables, so charts follow a theme change without a reload.
 *   Chart files never write a hex value (a test fails on any colour literal there).
 *
 * Checks: tokens.test.ts asserts WCAG contrast for every pair in CONTRAST_PAIRS and the ramps'
 * light ends in both themes. Series, negative and caution were validated with the dataviz
 * skill's validate_palette.js (--pairs all), and each ramp with --ordinal, against each theme's
 * panel surface; the numbers are in docs/phase-reports/phase-4.5.md.
 */

export type ThemeName = "light" | "dark";

export interface ColorTokens {
  /** Page background. */
  paper: string;
  /** Panels, inputs, menus, chart tooltips. */
  surface: string;
  /** Recessed areas: nav rail, Source panel, filter disclosure. */
  sunken: string;
  ink: string;
  inkSecondary: string;
  inkMuted: string;
  /** Decorative rules and panel borders (not a boundary anyone needs to see to use the UI). */
  rule: string;
  /** Borders of inputs and buttons: 3:1 or more against paper and surface. */
  control: string;
  /** The primary series, buttons and focus ring. */
  primary: string;
  /** Links and selected text: 4.5:1 on paper, surface and the primary wash. */
  primaryStrong: string;
  /** Text on a primary button. */
  onPrimary: string;
  /** Late deliveries, low scores: the "bad" side of a measure (chart marks, borders). */
  negative: string;
  /**
   * "Worse" and error text: 4.5:1 or more on every background it sits on. In dark mode the
   * chart colour is only 4.2:1 on a panel, so text gets a lighter step of the same hue.
   */
  negativeText: string;
  /** Only for clipped ranges, partial periods and small samples, always with a pattern or label. */
  caution: string;
  cautionText: string;
  primaryWash: string;
  negativeWash: string;
  cautionWash: string;
  /** The sign-in page's colour field and the text on it. */
  hero: string;
  heroInk: string;
  heroInkMuted: string;
  /** Contour lines on the sign-in page: decoration only, never text or data. */
  contour: string;
  contourStrong: string;
  /** Behind a modal dialog (8-digit hex: colour and opacity). */
  scrim: string;
}

export const LIGHT: ColorTokens = {
  paper: "#F2F5F7",
  surface: "#FFFFFF",
  sunken: "#E8EEF2",
  ink: "#0F2537",
  inkSecondary: "#3A5164",
  inkMuted: "#52687A",
  rule: "#D3DCE3",
  control: "#6B8090",
  primary: "#2A72AE",
  primaryStrong: "#18507F",
  onPrimary: "#FFFFFF",
  negative: "#B02F5F",
  negativeText: "#B02F5F",
  caution: "#A87410",
  cautionText: "#7F5607",
  primaryWash: "#E3EEF7",
  negativeWash: "#F7E6EC",
  cautionWash: "#F8EEDB",
  hero: "#0F2537",
  heroInk: "#EAF2F8",
  heroInkMuted: "#A9C0D2",
  contour: "#3F7FB3",
  contourStrong: "#C79A3A",
  scrim: "#0F253773",
};

export const DARK: ColorTokens = {
  paper: "#0C1922",
  surface: "#13232F",
  sunken: "#0F1E29",
  ink: "#E5EDF3",
  inkSecondary: "#B1C2CF",
  inkMuted: "#8FA3B3",
  rule: "#233747",
  control: "#6E8798",
  primary: "#3F8CC6",
  primaryStrong: "#8EC3EC",
  onPrimary: "#06131D",
  negative: "#D2588C",
  negativeText: "#E06C99",
  caution: "#B98A1C",
  cautionText: "#E2B95A",
  primaryWash: "#16324A",
  negativeWash: "#2C121E",
  cautionWash: "#33270F",
  hero: "#081620",
  heroInk: "#E5EDF3",
  heroInkMuted: "#9AB3C6",
  contour: "#2F6E9E",
  contourStrong: "#8A6A22",
  scrim: "#000000A6",
};

/**
 * Sequential ramps (one hue, 6 or 7 steps, OKLab-interpolated), low value first. In dark mode
 * the high end is a bright, saturated colour, never near-white. The low end clears
 * 2:1 against the panel surface, so the faintest cell is still visible (Phase 3's ramp didn't).
 * "negative" is for measures where more is worse (late rate on the map).
 */
export const RAMPS: Record<ThemeName, { sequential: string[]; negative: string[] }> = {
  light: {
    sequential: ["#94B6D6", "#7C9FC0", "#6688AA", "#4F7294", "#3A5D80", "#24486B", "#0E3457"],
    negative: ["#E09AB4", "#CD839E", "#BA6D88", "#A75773", "#94425F", "#812B4B", "#6E1238"],
  },
  dark: {
    // Six steps: ending on a bright, saturated colour (not near-white, Rohit's review of
    // 2026-12-01) leaves room for six steps 0.06 or more apart in lightness, not seven.
    sequential: ["#2B5C86", "#376E9D", "#4481B5", "#5095CD", "#5EA9E6", "#6BBDFF"],
    negative: ["#8A3459", "#A0456C", "#B75580", "#CF6795", "#E778AA", "#FF8AC0"],
  },
};

/** Pairs that carry text or a boundary, with the WCAG minimum each must meet (tokens.test.ts). */
export const CONTRAST_PAIRS: readonly [keyof ColorTokens, keyof ColorTokens, number][] = [
  ["ink", "paper", 4.5],
  ["ink", "surface", 4.5],
  ["ink", "sunken", 4.5],
  ["inkSecondary", "paper", 4.5],
  ["inkSecondary", "surface", 4.5],
  ["inkSecondary", "sunken", 4.5],
  ["inkMuted", "paper", 4.5],
  ["inkMuted", "surface", 4.5],
  ["inkMuted", "sunken", 4.5],
  ["primaryStrong", "paper", 4.5],
  ["primaryStrong", "surface", 4.5],
  ["primaryStrong", "sunken", 4.5],
  ["primaryStrong", "primaryWash", 4.5],
  ["onPrimary", "primary", 4.5],
  ["cautionText", "paper", 4.5],
  ["cautionText", "surface", 4.5],
  ["cautionText", "cautionWash", 4.5],
  ["negative", "negativeWash", 4.5],
  // Text in the negative colour ("worse" on Overview cards, errors): CI's fixture data showed
  // "lower (worse)" at 4.21:1 on a dark panel when the chart colour was used for text.
  ["negativeText", "surface", 4.5],
  ["negativeText", "paper", 4.5],
  ["negativeText", "sunken", 4.5],
  ["negativeText", "negativeWash", 4.5],
  ["ink", "negativeWash", 4.5],
  ["heroInk", "hero", 4.5],
  ["heroInkMuted", "hero", 4.5],
  ["control", "paper", 3],
  ["control", "surface", 3],
  ["primary", "paper", 3],
  ["primary", "surface", 3],
  ["negative", "surface", 3],
  ["caution", "surface", 3],
];

/** Type scale: Instrument Sans, ratio about 1.2 from 16 px. [size, line height, tracking]. */
export const TYPE_SCALE = {
  xs: ["0.75rem", "1rem", "0"],
  sm: ["0.8125rem", "1.25rem", "0"],
  base: ["0.875rem", "1.375rem", "0"],
  md: ["1rem", "1.5rem", "0"],
  lg: ["1.125rem", "1.625rem", "-0.005em"],
  xl: ["1.25rem", "1.75rem", "-0.01em"],
  "2xl": ["1.5rem", "2rem", "-0.015em"],
  "3xl": ["1.75rem", "2.25rem", "-0.02em"],
  "4xl": ["2.125rem", "2.5rem", "-0.02em"],
  "5xl": ["2.5rem", "2.875rem", "-0.025em"],
} as const;

/** Radius by role, not one value for everything. */
export const RADIUS = { control: "0.25rem", panel: "0.5rem", dialog: "0.75rem" } as const;

/** Elevation: panels are flat with a rule; only floating layers (palette, menus) cast a shadow. */
export const ELEVATION: Record<ThemeName, { popover: string }> = {
  light: { popover: "0 12px 32px -12px rgb(15 37 55 / 0.28), 0 2px 6px rgb(15 37 55 / 0.08)" },
  dark: { popover: "0 16px 40px -12px rgb(0 0 0 / 0.6), 0 0 0 1px rgb(255 255 255 / 0.04)" },
};

/** Motion. Everything is switched off under prefers-reduced-motion (globals.css and JS). */
export const MOTION = {
  fast: "120ms",
  base: "200ms",
  slow: "320ms",
  ease: "cubic-bezier(0.2, 0, 0, 1)",
} as const;

const kebab = (name: string) => name.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`);

function themeDeclarations(theme: ThemeName): string {
  const colors = theme === "light" ? LIGHT : DARK;
  const lines = Object.entries(colors).map(([name, value]) => `--co-${kebab(name)}:${value}`);
  RAMPS[theme].sequential.forEach((v, i) => lines.push(`--co-seq-${i + 1}:${v}`));
  RAMPS[theme].negative.forEach((v, i) => lines.push(`--co-seq-neg-${i + 1}:${v}`));
  lines.push(`--co-shadow-popover:${ELEVATION[theme].popover}`);
  lines.push(`color-scheme:${theme}`);
  return lines.join(";");
}

function staticDeclarations(): string {
  const lines: string[] = [];
  for (const [name, [size, leading, tracking]] of Object.entries(TYPE_SCALE)) {
    lines.push(`--co-text-${name}:${size}`, `--co-leading-${name}:${leading}`);
    lines.push(`--co-tracking-${name}:${tracking}`);
  }
  for (const [name, value] of Object.entries(RADIUS)) lines.push(`--co-radius-${name}:${value}`);
  for (const [name, value] of Object.entries(MOTION)) lines.push(`--co-motion-${name}:${value}`);
  return lines.join(";");
}

/**
 * The token stylesheet. Light on :root; dark when the user picked dark, or when the system is
 * dark and the user didn't pick light. The server sets data-theme from the co_theme cookie, so
 * the first paint is already right.
 */
export function tokenStylesheet(): string {
  const dark = themeDeclarations("dark");
  return [
    `:root{${staticDeclarations()};${themeDeclarations("light")}}`,
    `:root[data-theme=dark]{${dark}}`,
    `@media (prefers-color-scheme: dark){:root:not([data-theme=light]){${dark}}}`,
  ].join("\n");
}

/** The colours charts may use: roles, not hues, so a chart reads "negative", never "pink". */
export interface ChartColors {
  series: string;
  negative: string;
  caution: string;
  text: string;
  textSecondary: string;
  textMuted: string;
  axis: string;
  grid: string;
  surface: string;
  /** The 2px gap ring between adjacent or overlapping marks (the panel background). */
  gap: string;
  sequential: string[];
  sequentialNegative: string[];
}

export function chartColorsFor(theme: ThemeName): ChartColors {
  const c = theme === "light" ? LIGHT : DARK;
  return {
    series: c.primary,
    negative: c.negative,
    caution: c.caution,
    text: c.ink,
    textSecondary: c.inkSecondary,
    textMuted: c.inkMuted,
    axis: c.inkMuted,
    grid: c.rule,
    surface: c.surface,
    gap: c.surface,
    sequential: [...RAMPS[theme].sequential],
    sequentialNegative: [...RAMPS[theme].negative],
  };
}

/** Which theme the page is showing now: data-theme if set, otherwise the system setting. */
export function activeTheme(): ThemeName {
  if (typeof document === "undefined") return "light";
  const picked = document.documentElement.dataset.theme;
  if (picked === "light" || picked === "dark") return picked;
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export const THEME_COOKIE = "co_theme";
export type ThemeChoice = "system" | ThemeName;

export function parseThemeChoice(value: string | undefined | null): ThemeChoice {
  return value === "light" || value === "dark" ? value : "system";
}
