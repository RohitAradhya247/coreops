import type { Metadata } from "next";

import { ChatPanel } from "@/components/chat/chat-panel";
import { PageHeader } from "@/components/page/page-header";
import { formatDay } from "@/lib/format/dates";
import { SUGGESTIONS } from "@/lib/chat/format";
import { pageById, pagesFor } from "@/lib/pages";
import { requirePage } from "@/server/auth";
import { getChatHistory } from "@/server/chat";
import { getMeta } from "@/server/data";

const page = pageById("ask");
export const metadata: Metadata = { title: page.title };

/** The chatbot (docs/plans/phase-4.md, section 8). Every role, within its own data scope. */
export default async function AskPage() {
  const session = await requirePage("ask");
  const [meta, history] = await Promise.all([getMeta(), getChatHistory()]);
  const role = session.me.role;
  const dashboards = pagesFor(session.me.permissions).filter((p) => p.kind === "dashboard");
  return (
    <>
      <PageHeader page={page} meta={meta} />
      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_18rem]">
        <ChatPanel suggestions={SUGGESTIONS[role] ?? []} pages={dashboards} />
        <aside
          aria-labelledby="recent-title"
          className="flex flex-col gap-3 self-start rounded-panel border border-rule bg-sunken p-4 text-sm"
        >
          <h2 id="recent-title" className="font-semibold text-ink">
            Your recent questions
          </h2>
          {!history.ok ? (
            <p className="text-ink-muted">Couldn&apos;t load your recent questions.</p>
          ) : history.data.length === 0 ? (
            <p className="text-ink-muted">None yet.</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {history.data.slice(0, 12).map((turn) => (
                <li
                  key={`${turn.conversation_id}-${turn.occurred_at}`}
                  className="text-ink-secondary"
                >
                  <span className="text-ink">{turn.question}</span>
                  <span className="block text-xs text-ink-muted">
                    {formatDay(turn.occurred_at.slice(0, 10))} · {turn.status}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </aside>
      </div>
    </>
  );
}
