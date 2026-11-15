import "server-only";

import type { ApiResult } from "@/lib/api/failure";
import type { ChatAnswer, ChatHistoryTurn, DocumentPage } from "@/lib/api/types";

import { createApiClient, settle, CHAT_TIMEOUT_MS } from "./api";
import { apiForRequest, handleUnauthorized } from "./auth";
import { clientAddress, readToken } from "./session";

/** POST /v1/chat/ask with the session's token. The browser never calls the API. */
export async function askChat(
  question: string,
  conversationId: string | null,
): Promise<ApiResult<ChatAnswer>> {
  const api = createApiClient({
    token: await readToken(),
    clientAddress: await clientAddress(),
    timeoutMs: CHAT_TIMEOUT_MS,
  });
  return settle(
    api.POST("/v1/chat/ask", {
      body: { question, ...(conversationId ? { conversation_id: conversationId } : {}) },
    }),
    "chat_ask",
  );
}

export async function getChatHistory(): Promise<ApiResult<ChatHistoryTurn[]>> {
  const api = await apiForRequest();
  const result = await settle(api.GET("/v1/chat/history"), "chat_history");
  if (!result.ok) {
    await handleUnauthorized(result.failure);
    return result;
  }
  return { ok: true, data: result.data.data };
}

export async function getDocument(slug: string): Promise<ApiResult<DocumentPage>> {
  const api = await apiForRequest();
  const result = await settle(api.GET("/v1/docs/{slug}", { params: { path: { slug } } }), "doc");
  if (!result.ok) await handleUnauthorized(result.failure);
  return result;
}
