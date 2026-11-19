/**
 * Showing a chatbot answer (docs/plans/phase-4.md, section 8). Pure functions, no server or
 * browser APIs, so they run in the client component and in tests.
 *
 * The answer is plain text: it is split into paragraphs and rendered as text, never as HTML or
 * markdown, so nothing in an answer can become a link, an image or a script.
 */

import type { ChatAnswer, ResultColumn } from "@/lib/api/types";
import { formatDay } from "@/lib/format/dates";
import { SMALL_SAMPLE, formatBRL, formatCount, formatPercent } from "@/lib/format/numbers";

export type Cell = ChatAnswer["rows"][number][number];

const DECIMAL = /^(-)?(\d+)(?:\.(\d+))?$/;

/**
 * Round a decimal string half away from zero, without a float: "137.6247266" → "137.62".
 * Anything that isn't a plain decimal is returned unchanged.
 */
export function roundDecimal(value: string, places: number): string {
  const match = value.match(DECIMAL);
  if (!match) return value;
  const [, sign, whole, fraction = ""] = match;
  const digits = BigInt(whole + fraction.padEnd(places + 1, "0").slice(0, places + 1));
  const rounded = (digits + BigInt(5)) / BigInt(10);
  const text = rounded.toString().padStart(places + 1, "0");
  const intPart = text.slice(0, text.length - places) || "0";
  const fracPart = places > 0 ? `.${text.slice(text.length - places)}` : "";
  const negative = sign && rounded !== BigInt(0);
  return `${negative ? "-" : ""}${intPart}${fracPart}`;
}

function asNumber(cell: Cell): number | null {
  if (typeof cell === "number") return cell;
  if (typeof cell === "string" && DECIMAL.test(cell)) return Number(cell);
  return null;
}

const NUMBER = new Intl.NumberFormat("en-US", { maximumFractionDigits: 4 });

/** One result cell as text, by the column's kind. null is "No data", never 0. */
export function formatCell(cell: Cell, kind: ResultColumn["kind"]): string {
  if (cell === null) return "No data";
  if (typeof cell === "boolean") return cell ? "Yes" : "No";
  const numeric = asNumber(cell);
  switch (kind) {
    case "money":
      return typeof cell === "string" && DECIMAL.test(cell)
        ? formatBRL(roundDecimal(cell, 2))
        : String(cell);
    case "rate":
      return numeric !== null && numeric >= 0 && numeric <= 1
        ? formatPercent(numeric)
        : String(cell);
    case "count":
      return numeric !== null ? formatCount(numeric) : String(cell);
    case "date":
      return typeof cell === "string" ? formatDay(cell.slice(0, 10)) : String(cell);
    case "number":
      return numeric !== null ? NUMBER.format(numeric) : String(cell);
    default:
      return String(cell);
  }
}

/** True when a row's n (any of the answer's n columns) is under the small-sample threshold. */
export function isSmallSampleRow(answer: ChatAnswer, row: Cell[]): boolean {
  return answer.columns.some((column, i) => {
    if (!answer.n_columns.includes(column.name)) return false;
    const n = asNumber(row[i]);
    return n !== null && n < SMALL_SAMPLE;
  });
}

/** Rows as the DataTable wants them: formatted strings, small samples labelled. */
export function tableFor(answer: ChatAnswer): {
  columns: { key: string; label: string; numeric: boolean }[];
  rows: Record<string, string>[];
} {
  const columns = answer.columns.map((c, i) => ({
    key: String(i),
    label: c.name,
    numeric: c.kind !== "text" && c.kind !== "date",
  }));
  const rows = answer.rows.map((row) => {
    const small = isSmallSampleRow(answer, row);
    return Object.fromEntries(
      answer.columns.map((c, i) => {
        const text = formatCell(row[i], c.kind);
        return [String(i), small && c.kind === "rate" ? `${text} (small sample)` : text];
      }),
    );
  });
  return { columns, rows };
}

/** Plain-text paragraphs (split on blank lines). */
export function paragraphs(text: string): string[] {
  return text
    .split(/\n\s*\n/)
    .map((p) => p.trim())
    .filter(Boolean);
}

export type DocBlock =
  { kind: "paragraph"; text: string } | { kind: "list"; ordered: boolean; items: string[] };

/**
 * A document section's markdown as plain blocks: paragraphs and lists. Emphasis markers and
 * quote markers are dropped; nothing becomes a link or HTML.
 */
export function documentBlocks(text: string): DocBlock[] {
  return paragraphs(text).map((block) => {
    const lines = block.split("\n").map((l) => l.replace(/\*\*|__/g, "").replace(/^>\s?/, ""));
    const bullet = lines.every((l) => /^\s*[-*]\s+/.test(l));
    const numbered = lines.every((l) => /^\s*\d+\.\s+/.test(l));
    if (bullet || numbered) {
      const items = lines.map((l) => l.replace(/^\s*(?:[-*]|\d+\.)\s+/, ""));
      return { kind: "list", ordered: numbered, items };
    }
    return { kind: "paragraph", text: lines.join(" ") };
  });
}

/** Questions to start from, per role (each one inside that role's scope). */
export const SUGGESTIONS: Record<string, string[]> = {
  exec: [
    "What was GMV by month in 2018?",
    "Which 10 product categories had the highest GMV in 2017?",
    "What is the late delivery rate by customer state?",
    "What does the refund policy say about late deliveries?",
  ],
  analyst: [
    "What is the average order value by customer state?",
    "Which sellers with at least 30 delivered orders have the highest late rate?",
    "How does the review score differ between late and on-time orders?",
    "How is the outcome maturity cut-off defined?",
  ],
  support: [
    "How many orders are in each order status?",
    "What share of reviews are 1 or 2 stars, by month?",
    "Show recent 1-star review comments about late delivery.",
    "How fast must support reply to a 1-star review?",
  ],
  admin: [
    "How many orders were placed in each month of 2018?",
    "What is the late rate by seller state?",
    "What commission does the Marketplace charge sellers?",
  ],
};
