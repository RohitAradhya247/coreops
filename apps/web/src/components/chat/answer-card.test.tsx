import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { ChatAnswer } from "@/lib/api/types";
import { pageById } from "@/lib/pages";

import { AnswerCard } from "./answer-card";

function answer(overrides: Partial<ChatAnswer> = {}): ChatAnswer {
  return {
    request_id: "00000000-0000-0000-0000-000000000001",
    conversation_id: "00000000-0000-0000-0000-000000000002",
    status: "answered",
    route: "sql",
    refusal_kind: null,
    answer: "The late rate is 7.07% (n = 83,852).",
    sql: "SELECT avg(is_late::int) AS late_rate, count(is_late) AS n FROM chat.delivery_outcomes LIMIT 201",
    views: ["delivery_outcomes"],
    columns: [
      { name: "late_rate", kind: "rate" },
      { name: "n", kind: "count" },
    ],
    rows: [["0.0707", 83852]],
    row_count: 1,
    truncated: false,
    n_columns: ["n"],
    rules_applied: [
      {
        code: "mature_only",
        text: "Mature orders only: placed up to 1 Jul 2018 (49-day maturity).",
      },
    ],
    filters_applied: ["Customer state: SP"],
    sources: [],
    warnings: [],
    test_mode: false,
    ...overrides,
  };
}

describe("AnswerCard", () => {
  it("shows the answer, rules, filters, result with its n, and the SQL that ran", () => {
    render(<AnswerCard answer={answer()} pages={[]} />);
    expect(screen.getByText("The late rate is 7.07% (n = 83,852).")).toBeInTheDocument();
    expect(screen.getByText(/Mature orders only/)).toBeInTheDocument();
    expect(screen.getByText("Customer state: SP")).toBeInTheDocument();
    const table = screen.getByRole("region", { name: "Query result: table" });
    expect(within(table).getByText("7.07%")).toBeInTheDocument();
    expect(within(table).getByText("83,852")).toBeInTheDocument();
    expect(screen.getByText(/SQL that ran/)).toBeInTheDocument();
    expect(screen.getByText(/chat\.delivery_outcomes LIMIT 201/)).toBeInTheDocument();
  });

  it("renders the answer as text, never as HTML", () => {
    const hostile = '<img src=x onerror="alert(1)"> [link](https://evil.example) **bold**';
    const { container } = render(<AnswerCard answer={answer({ answer: hostile })} pages={[]} />);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector('a[href^="https://evil"]')).toBeNull();
    expect(screen.getByText(hostile)).toBeInTheDocument();
  });

  it("shows an out-of-role refusal with the pages the role can open", () => {
    render(
      <AnswerCard
        answer={answer({
          status: "refused",
          refusal_kind: "out_of_role",
          answer: "Your role (support) can't see revenue figures.",
          sql: null,
          columns: [],
          rows: [],
          rules_applied: [],
          filters_applied: [],
        })}
        pages={[pageById("delivery")]}
      />,
    );
    expect(screen.getByRole("note")).toHaveTextContent("can't see revenue");
    expect(screen.getByRole("link", { name: "Delivery performance" })).toHaveAttribute(
      "href",
      "/delivery",
    );
    expect(screen.queryByText(/SQL that ran/)).toBeNull();
  });

  it("lists cited sources with a link to the section and the quote", () => {
    render(
      <AnswerCard
        answer={answer({
          route: "docs",
          sql: null,
          columns: [],
          rows: [],
          rules_applied: [],
          filters_applied: [],
          answer: "Customers can cancel within 7 days of delivery.",
          sources: [
            {
              slug: "refund-policy",
              title: "Refund and returns policy",
              section: "Refund and returns policy › Right of withdrawal › Who can use it",
              anchor: "who-can-use-it",
              quote: "Any customer can cancel a purchase for any reason within 7 calendar days",
            },
          ],
        })}
        pages={[]}
      />,
    );
    const sources = screen.getByRole("region", { name: "Sources" });
    expect(within(sources).getByRole("link")).toHaveAttribute(
      "href",
      "/docs/refund-policy#who-can-use-it",
    );
    expect(within(sources).getByText(/within 7 calendar days/)).toBeInTheDocument();
  });

  it("marks clipped periods and test-mode answers", () => {
    render(
      <AnswerCard
        answer={answer({
          test_mode: true,
          rules_applied: [{ code: "clipped_maturity", text: "Counted to 1 Jul 2018." }],
        })}
        pages={[]}
      />,
    );
    expect(screen.getByText(/Test mode/)).toBeInTheDocument();
    expect(screen.getByText("Counted to 1 Jul 2018.")).toHaveAttribute(
      "data-rule",
      "clipped_maturity",
    );
  });
});
