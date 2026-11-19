/**
 * The Cmd+K palette's items (docs/plans/phase-4.5.md, section 2): the pages this role can open,
 * and "Ask CoreOps" with the typed text when the role can use the chatbot. Pure, so it's tested
 * without a browser; components/shell/command-palette.tsx draws it.
 */

import type { AppPage } from "@/lib/pages";

export type PaletteItem =
  | { kind: "page"; id: string; label: string; hint: string; page: AppPage }
  | { kind: "ask"; id: "ask"; label: string; hint: string; question: string };

/** Lower case, accents removed, so "satisfacao" finds "Satisfação" and "SALES" finds "Sales". */
export function fold(text: string): string {
  return text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .trim();
}

/** 0 = title starts with the query, 1 = a title word starts with it, 2 = summary has it. */
function rank(page: AppPage, query: string): number | null {
  const title = fold(page.title);
  if (title.startsWith(query)) return 0;
  if (title.split(/\s+/).some((w) => w.startsWith(query))) return 1;
  if (fold(page.summary).includes(query)) return 2;
  return null;
}

export const ASK_MAX_LENGTH = 500;

export function paletteItems(pages: readonly AppPage[], rawQuery: string): PaletteItem[] {
  const query = fold(rawQuery);
  const canAsk = pages.some((p) => p.id === "ask");
  const ranked = pages
    .map((page, order) => ({ page, order, score: query ? rank(page, query) : 0 }))
    .filter((r): r is { page: AppPage; order: number; score: number } => r.score !== null)
    .sort((a, b) => a.score - b.score || a.order - b.order)
    .map(({ page }): PaletteItem => ({
      kind: "page",
      id: `page-${page.id}`,
      label: page.title,
      hint: page.summary,
      page,
    }));
  const question = rawQuery.trim().slice(0, ASK_MAX_LENGTH);
  if (!canAsk || question.length === 0) return ranked;
  const ask: PaletteItem = {
    kind: "ask",
    id: "ask",
    label: `Ask CoreOps: ${question}`,
    hint: "Opens Ask CoreOps with this question filled in. Nothing is sent until you press Ask.",
    question,
  };
  // A question that matches no page is most likely meant for the chatbot.
  return ranked.length === 0 ? [ask] : [...ranked, ask];
}

/** Session storage key the Ask page reads once, so a question never goes into a URL. */
export const ASK_PREFILL_KEY = "coreops:ask-prefill";
/** Event for when the palette is used on the Ask page itself. */
export const ASK_PREFILL_EVENT = "coreops:ask-prefill";
