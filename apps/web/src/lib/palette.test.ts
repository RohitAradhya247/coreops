import { describe, expect, it } from "vitest";

import { PAGES, pagesFor } from "./pages";
import { fold, paletteItems } from "./palette";

const ALL = [...PAGES];
const SUPPORT = pagesFor(["meta:read", "summary:read", "catalog:read", "chat:use", "orders:read"]);

const labels = (q: string, pages = ALL) => paletteItems(pages, q).map((i) => i.label);

describe("paletteItems", () => {
  it("lists every page the role can open, in navigation order, when empty", () => {
    expect(labels("")).toEqual(ALL.map((p) => p.title));
  });

  it("ranks a title prefix before a word match before a summary match", () => {
    expect(labels("s").slice(0, 3)).toEqual([
      "Sales overview",
      "Seller performance",
      "Customer satisfaction",
    ]);
  });

  it("ignores case and accents", () => {
    expect(fold("Satisfação")).toBe("satisfacao");
    expect(labels("DELIV")[0]).toBe("Delivery performance");
  });

  it("offers Ask CoreOps with the typed text after matching pages", () => {
    const items = paletteItems(ALL, "late");
    expect(items.at(-1)).toMatchObject({ kind: "ask", question: "late" });
  });

  it("puts Ask first when no page matches", () => {
    const items = paletteItems(ALL, "how many orders were late in SP?");
    expect(items).toHaveLength(1);
    expect(items[0]).toMatchObject({ kind: "ask", question: "how many orders were late in SP?" });
  });

  it("never shows support a page it can't open", () => {
    expect(labels("sales", SUPPORT)).not.toContain("Sales overview");
    expect(labels("", SUPPORT)).toEqual([
      "Overview",
      "Delivery performance",
      "Customer satisfaction",
      "Ask CoreOps",
    ]);
  });

  it("has no Ask item for a role without the chatbot", () => {
    const noChat = ALL.filter((p) => p.id !== "ask");
    expect(paletteItems(noChat, "anything").some((i) => i.kind === "ask")).toBe(false);
  });

  it("caps the question length", () => {
    const item = paletteItems(ALL, "x".repeat(900)).at(-1);
    expect(item?.kind === "ask" && item.question.length).toBe(500);
  });
});
