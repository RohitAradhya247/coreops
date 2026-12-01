"use client";

import { useActionState, useEffect, useRef } from "react";

import { ask, type AskState } from "@/app/(app)/ask/actions";
import type { AppPage } from "@/lib/pages";
import { ASK_PREFILL_EVENT, ASK_PREFILL_KEY } from "@/lib/palette";

import { AnswerCard } from "./answer-card";

const INITIAL: AskState = { conversationId: null, turns: [], signIn: null };

/**
 * The conversation. The form posts to a Server Action, so it works without JavaScript too; the
 * answer can take 10 to 30 seconds (three model calls), which the pending state says.
 */
export function ChatPanel({ suggestions, pages }: { suggestions: string[]; pages: AppPage[] }) {
  const [state, action, pending] = useActionState(ask, INITIAL);
  const input = useRef<HTMLTextAreaElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const prefill = useRef<string | null>(null);

  useEffect(() => {
    if (state.signIn) window.location.assign(state.signIn);
  }, [state.signIn]);

  useEffect(() => {
    if (!pending && input.current) input.current.value = "";
  }, [pending, state.turns.length]);

  // A question typed into the Cmd+K palette: fill it in and focus, never send it on its own.
  useEffect(() => {
    const fill = (text: string | null) => {
      if (!text || !input.current) return;
      input.current.value = text;
      input.current.focus();
    };
    // Read once and remembered: React may run this effect twice in development, after the
    // effect above has cleared the box.
    if (prefill.current === null) {
      try {
        prefill.current = sessionStorage.getItem(ASK_PREFILL_KEY) ?? "";
        sessionStorage.removeItem(ASK_PREFILL_KEY);
      } catch {
        // Storage can be unavailable (private mode); the palette also sends the event below.
        prefill.current = "";
      }
    }
    fill(prefill.current);
    const onPrefill = (event: Event) => fill((event as CustomEvent<string>).detail);
    window.addEventListener(ASK_PREFILL_EVENT, onPrefill);
    return () => window.removeEventListener(ASK_PREFILL_EVENT, onPrefill);
  }, []);

  const askSuggestion = (text: string) => {
    if (!input.current || !form.current) return;
    input.current.value = text;
    form.current.requestSubmit();
  };

  return (
    <div className="flex flex-col gap-8">
      {state.turns.length === 0 && (
        <section aria-label="Suggested questions" className="flex flex-col gap-3">
          <h2 className="text-sm font-semibold text-ink">Try asking</h2>
          <ul className="flex flex-wrap gap-2">
            {suggestions.map((s) => (
              <li key={s}>
                <button
                  type="button"
                  disabled={pending}
                  onClick={() => askSuggestion(s)}
                  className="rounded-full border border-control px-3 py-1.5 text-left text-sm text-ink hover:bg-brand-wash disabled:opacity-60"
                >
                  {s}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <ol className="flex flex-col gap-10" aria-label="Conversation">
        {state.turns.map((turn, i) => (
          <li key={i} className="flex flex-col gap-4">
            <p className="w-fit max-w-[65ch] rounded-lg bg-brand-wash px-4 py-2 text-ink">
              <span className="sr-only">You asked: </span>
              {turn.question}
            </p>
            {turn.answer ? (
              <AnswerCard answer={turn.answer} pages={pages} />
            ) : (
              <p role="alert" className="text-negative-text">
                {turn.error}
              </p>
            )}
          </li>
        ))}
      </ol>

      <p aria-live="polite" className="text-sm text-ink-secondary">
        {pending ? "Reading your question, writing the query and checking the answer…" : ""}
      </p>

      <form ref={form} action={action} className="flex flex-col gap-3">
        <label htmlFor="question" className="font-medium text-ink">
          {state.turns.length ? "Ask a follow-up" : "Your question"}
        </label>
        <textarea
          ref={input}
          id="question"
          name="question"
          required
          maxLength={1000}
          rows={3}
          placeholder="For example: what is the late delivery rate by customer state?"
          className="rounded-control border border-control bg-surface px-3 py-2 text-md text-ink"
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              form.current?.requestSubmit();
            }
          }}
        />
        <div className="flex flex-wrap gap-3">
          <button
            type="submit"
            disabled={pending}
            className="rounded-control bg-brand px-4 py-2 font-semibold text-on-brand hover:bg-brand-strong hover:text-surface disabled:opacity-60"
          >
            {pending ? "Answering…" : "Ask"}
          </button>
          {state.turns.length > 0 && (
            <button
              type="submit"
              name="intent"
              value="new-conversation"
              formNoValidate
              disabled={pending}
              className="rounded-control border border-control px-4 py-2 text-ink hover:bg-brand-wash"
            >
              New conversation
            </button>
          )}
        </div>
        <p className="text-xs text-ink-muted">
          Answers come only from the CoreOps data your role can see and the company documents. Each
          answer shows the SQL that ran and the sources it used. Questions are recorded.
        </p>
      </form>
    </div>
  );
}
