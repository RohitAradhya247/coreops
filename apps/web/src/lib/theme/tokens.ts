/**
 * Design tokens: the ONE place colours are defined (docs/plans/phase-3.md, section 8).
 *
 * - The root layout turns them into CSS custom properties (`--co-*`) on <html>, and
 *   globals.css maps the shadcn variables onto those, so CSS and charts share one source.
 * - Chart code imports CHART_COLORS / SEQUENTIAL from here and never writes a hex value
 *   (a test fails on any hex literal under src/components/charts/).
 *
 * Checks (2026-11-15):
 * - Series colours, validated with the dataviz skill's validate_palette.js
 *   (light, all pairs): primary, negative and caution pass lightness, chroma, colour-blind
 *   separation (worst ΔE 13.0, protan), normal-vision separation (20.6) and 3:1 contrast.
 *   Deep teal was the first choice for the primary series, but it failed both the chroma
 *   floor and colour-blind separation against the raspberry, so the primary series is blue.
 * - Text on paper (WCAG): ink 14.5:1, secondary 6.7:1, muted 4.9:1, link 7.9:1,
 *   caution text 5.3:1. Control borders 4.2:1 (non-text 3:1 rule).
 */

export const COLORS = {
  /** Page background: a cool off-white, not cream. */
  paper: "#F6F7F5",
  /** Raised surfaces: inputs, menus, chart tooltips. */
  surface: "#FFFFFF",
  ink: "#17262B",
  inkSecondary: "#4A5A60",
  inkMuted: "#5F6E73",
  /** Decorative rules between sections (not a boundary anyone needs to see to use the UI). */
  rule: "#D9DEDC",
  /** Borders of inputs and buttons: 3:1 or more against paper. */
  control: "#6F7D82",
  /** The primary series, links and focus. */
  primary: "#1F6FB2",
  primaryStrong: "#164F80",
  /** Late deliveries, low scores: the "bad" side of a measure. */
  negative: "#B3306B",
  /** Only for clipped ranges and small samples, always with a pattern and a label. */
  caution: "#A8740A",
  cautionText: "#8A5F08",
  /** Tinted backgrounds for notices. */
  primaryWash: "#E8F0F8",
  negativeWash: "#F8E9EF",
  cautionWash: "#FBF2E1",
} as const;

/** Sequential ramp (one hue, light → dark) for magnitude: the category × month heatmap. */
export const SEQUENTIAL = [
  "#E3EDF7",
  "#B9D1EA",
  "#86AFD9",
  "#4F88C2",
  "#1F6FB2",
  "#174F80",
  "#0F3557",
] as const;

/** What charts may use. Roles, not hues, so a chart reads "negative", never "pink". */
export const CHART_COLORS = {
  series: COLORS.primary,
  negative: COLORS.negative,
  caution: COLORS.caution,
  text: COLORS.ink,
  textSecondary: COLORS.inkSecondary,
  textMuted: COLORS.inkMuted,
  axis: COLORS.inkMuted,
  grid: COLORS.rule,
  surface: COLORS.surface,
  paper: COLORS.paper,
  /** The 2px gap ring between adjacent or overlapping marks. */
  gap: COLORS.paper,
} as const;

/** CSS custom properties for <html style={...}>. Style attributes are allowed by the CSP. */
export function tokenCssVariables(): Record<string, string> {
  const vars: Record<string, string> = {};
  for (const [name, value] of Object.entries(COLORS)) {
    vars[`--co-${name.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`] = value;
  }
  SEQUENTIAL.forEach((value, i) => {
    vars[`--co-seq-${i + 1}`] = value;
  });
  return vars;
}
