"use server";

import type { ApiFailure } from "@/lib/api/failure";
import type { ChatAnswer } from "@/lib/api/types";
import { loginUrl } from "@/lib/pages";
import { askChat } from "@/server/chat";
import { log } from "@/server/log";
import { readToken } from "@/server/session";

/** Turns kept in the page's state; older ones stay in "Your recent questions". */
const KEEP_TURNS = 10;
const MAX_QUESTION = 1000;

export interface AskTurn {
  question: string;
  answer: ChatAnswer | null;
  /** When the API refused the request itself (limit reached, not configured, ...). */
  error: string | null;
}

export interface AskState {
  conversationId: string | null;
  turns: AskTurn[];
  /** Set when the session ended: the page sends the user to sign in again. */
  signIn: string | null;
}

/** What the page says when the API refuses the request (plan section 8). */
export async function askFailureMessage(failure: ApiFailure): Promise<string> {
  switch (failure.code) {
    case "chat_unconfigured":
      return "The chatbot isn't configured on this server.";
    case "chat_daily_limit":
    case "chat_paused":
      return failure.message;
    case "conversation_not_found":
      return "That conversation can't be continued. Start a new one.";
    case "marts_unavailable":
      return "The data hasn't been loaded yet, so there is nothing to ask about.";
    default:
      break;
  }
  if (failure.kind === "validation") return "Write a question of up to 1,000 characters.";
  if (failure.kind === "unavailable")
    return `CoreOps can't answer right now. Try again shortly.${failure.requestId ? ` (Request ${failure.requestId})` : ""}`;
  return "Something went wrong. Try again.";
}

/**
 * Ask one question. Runs on the server: the token stays in the httpOnly cookie, and only the
 * answer comes back. Next.js accepts Server Actions only as same-origin POSTs (CSRF), and the
 * API checks the token, the permission and that the conversation is the caller's own.
 */
export async function ask(previous: AskState, form: FormData): Promise<AskState> {
  // "intent", not "reset": a control named reset would shadow form.reset(), which React calls.
  if (form.get("intent") === "new-conversation")
    return { conversationId: null, turns: [], signIn: null };
  const question = String(form.get("question") ?? "")
    .trim()
    .slice(0, MAX_QUESTION);
  if (!question) return previous;
  if (!(await readToken())) return { ...previous, signIn: loginUrl("expired", "/ask") };
  const result = await askChat(question, previous.conversationId);
  if (!result.ok) {
    if (result.failure.kind === "unauthorized")
      return { ...previous, signIn: loginUrl("expired", "/ask") };
    const lost = result.failure.code === "conversation_not_found";
    const turn = { question, answer: null, error: await askFailureMessage(result.failure) };
    return {
      conversationId: lost ? null : previous.conversationId,
      turns: [...previous.turns, turn].slice(-KEEP_TURNS),
      signIn: null,
    };
  }
  log("info", "chat_answered", {
    status: result.data.status,
    route: result.data.route,
    request_id: result.data.request_id,
  });
  return {
    conversationId: result.data.conversation_id,
    turns: [...previous.turns, { question, answer: result.data, error: null }].slice(-KEEP_TURNS),
    signIn: null,
  };
}
