"use client";

import Link from "next/link";
import { useState } from "react";

import { DataTable } from "@/components/dashboard/data-table";
import type { ChatAnswer } from "@/lib/api/types";
import { paragraphs, tableFor } from "@/lib/chat/format";
import type { AppPage } from "@/lib/pages";

/**
 * One answered question (docs/plans/phase-4.md, section 8): the answer as plain text, the rules
 * and filters it applied, the result with its n, the SQL that ran, and the sources it cites.
 * Nothing here renders HTML from the answer: React escapes every string.
 */
export function AnswerCard({ answer, pages }: { answer: ChatAnswer; pages: AppPage[] }) {
  const refused = answer.status === "refused";
  const failed = answer.status === "failed" || answer.status === "sql_rejected";
  return (
    <div
      className="flex flex-col gap-4 rounded-panel border border-rule bg-surface p-4 sm:p-5"
      data-answer={answer.status}
    >
      {answer.test_mode && (
        <p className="w-fit rounded-control border-l-2 border-caution bg-caution-wash px-2 py-0.5 text-xs font-semibold text-caution-text">
          Test mode: a scripted answer, not the model
        </p>
      )}
      {answer.answer && (
        <div
          className={`flex flex-col gap-3 text-[1.05rem] leading-relaxed ${
            refused || failed
              ? "rounded-panel border border-rule bg-surface px-4 py-3 text-ink-secondary"
              : "text-ink"
          }`}
          role={refused || failed ? "note" : undefined}
        >
          {paragraphs(answer.answer).map((p, i) => (
            <p key={i}>{p}</p>
          ))}
        </div>
      )}
      {refused && answer.refusal_kind === "out_of_role" && pages.length > 0 && (
        <p className="text-sm text-ink-secondary">
          You can open:{" "}
          {pages.map((p, i) => (
            <span key={p.id}>
              {i > 0 && ", "}
              <Link href={p.path} className="text-brand-strong underline">
                {p.title}
              </Link>
            </span>
          ))}
          .
        </p>
      )}
      {answer.warnings.length > 0 && (
        <ul className="flex flex-col gap-1 text-sm text-caution-text">
          {answer.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
      <RulesAndFilters answer={answer} />
      {answer.columns.length > 0 && (
        <section aria-label="Result" className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold text-ink">
            Result{" "}
            <span className="font-normal text-ink-muted">
              ({answer.row_count} {answer.row_count === 1 ? "row" : "rows"}
              {answer.truncated ? ", first 200 shown" : ""})
            </span>
          </h3>
          <DataTable caption="Query result" table={tableFor(answer)} />
        </section>
      )}
      {answer.sql && <SqlPanel sql={answer.sql} views={answer.views} />}
      {answer.sources.length > 0 && <Sources answer={answer} />}
    </div>
  );
}

function RulesAndFilters({ answer }: { answer: ChatAnswer }) {
  if (answer.rules_applied.length === 0 && answer.filters_applied.length === 0) return null;
  return (
    <dl className="flex flex-col gap-2 text-sm">
      {answer.rules_applied.length > 0 && (
        <div className="flex flex-wrap items-baseline gap-2">
          <dt className="font-semibold text-ink">Rules applied</dt>
          {answer.rules_applied.map((r) => (
            <dd
              key={r.code}
              data-rule={r.code}
              className={`rounded-full px-2.5 py-0.5 ${
                r.code.startsWith("clipped")
                  ? "bg-caution-wash text-caution-text"
                  : "bg-brand-wash text-brand-strong"
              }`}
            >
              {r.text}
            </dd>
          ))}
        </div>
      )}
      {answer.filters_applied.length > 0 && (
        <div className="flex flex-wrap items-baseline gap-2">
          <dt className="font-semibold text-ink">Filters applied</dt>
          <dd className="text-ink-secondary">{answer.filters_applied.join("; ")}</dd>
        </div>
      )}
    </dl>
  );
}

function SqlPanel({ sql, views }: { sql: string; views: string[] }) {
  const [copied, setCopied] = useState(false);
  return (
    <details className="rounded-control border border-rule bg-sunken">
      <summary className="cursor-pointer px-3 py-2 text-sm font-semibold text-ink">
        SQL that ran{" "}
        <span className="font-normal text-ink-muted">
          (as your role&apos;s read-only login, on {views.map((v) => `chat.${v}`).join(", ")})
        </span>
      </summary>
      <div className="flex flex-col gap-2 border-t border-rule px-3 py-2">
        <pre className="overflow-x-auto text-xs leading-relaxed whitespace-pre-wrap text-ink">
          {sql}
        </pre>
        <button
          type="button"
          className="w-fit rounded-control border border-control px-2.5 py-1 text-xs text-ink hover:bg-brand-wash"
          onClick={() => {
            void navigator.clipboard?.writeText(sql).then(() => setCopied(true));
          }}
        >
          {copied ? "Copied" : "Copy SQL"}
        </button>
      </div>
    </details>
  );
}

function Sources({ answer }: { answer: ChatAnswer }) {
  return (
    <section aria-label="Sources" className="flex flex-col gap-2">
      <h3 className="text-sm font-semibold text-ink">Sources (synthetic company documents)</h3>
      <ol className="flex flex-col gap-3">
        {answer.sources.map((s) => (
          <li key={`${s.slug}#${s.anchor}`} className="text-sm">
            <Link
              href={`/docs/${s.slug}#${s.anchor}`}
              className="font-medium text-brand-strong underline"
            >
              {s.section}
            </Link>
            <blockquote className="mt-1 border-l-2 border-rule pl-3 text-ink-secondary">
              {s.quote}
            </blockquote>
          </li>
        ))}
      </ol>
    </section>
  );
}
