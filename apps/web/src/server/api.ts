import "server-only";

import createClient from "openapi-fetch";

import { failureFromException, failureFromResponse, type ApiResult } from "@/lib/api/failure";
import type { paths } from "@/lib/api/schema";

import { log } from "./log";

/**
 * Typed API client for server code only. Types come from docs/api/openapi.json via
 * `pnpm gen:api`, so a renamed field or parameter is a compile error. The browser never calls
 * the API: pages render on the server with the token from the httpOnly cookie.
 */

/** Longer than the API's 15 s statement timeout, so the API's own error wins when it can. */
export const API_TIMEOUT_MS = 20_000;
/** A chatbot answer takes up to three model calls; the API gives up after 75 s. */
export const CHAT_TIMEOUT_MS = 90_000;

export function apiBaseUrl(): string {
  return process.env.API_INTERNAL_URL ?? "http://localhost:8001";
}

export interface ApiClientOptions {
  /** The API's JWT, from the session cookie. */
  token?: string | null;
  /** The browser's address as server.mjs resolved it (exactly one address). */
  clientAddress?: string | null;
  baseUrl?: string;
  fetchImpl?: typeof fetch;
  /** Defaults to API_TIMEOUT_MS; the chatbot call gets CHAT_TIMEOUT_MS. */
  timeoutMs?: number;
}

export type ApiClient = ReturnType<typeof createApiClient>;

export function createApiClient(options: ApiClientOptions = {}) {
  const fetchImpl = options.fetchImpl ?? fetch;
  const headers: Record<string, string> = {};
  if (options.token) headers.Authorization = `Bearer ${options.token}`;
  // The API trusts this only from the web container's fixed address (TRUSTED_PROXIES).
  if (options.clientAddress) headers["X-Forwarded-For"] = options.clientAddress;
  return createClient<paths>({
    baseUrl: options.baseUrl ?? apiBaseUrl(),
    headers,
    fetch: (request: Request) =>
      fetchImpl(
        new Request(request, {
          cache: "no-store",
          signal: AbortSignal.timeout(options.timeoutMs ?? API_TIMEOUT_MS),
        }),
      ),
  });
}

interface FetchOutcome<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** Turn an openapi-fetch call into an ApiResult, logging failures with the API's request id. */
export async function settle<T>(
  call: Promise<FetchOutcome<T>>,
  label: string,
): Promise<ApiResult<T>> {
  try {
    const { data, error, response } = await call;
    if (response.ok && data !== undefined) return { ok: true, data };
    const failure = failureFromResponse(response.status, error, response.headers);
    log(failure.kind === "unavailable" ? "error" : "warning", "api_call_failed", {
      call: label,
      status: failure.status,
      code: failure.code,
      request_id: failure.requestId,
    });
    return { ok: false, failure };
  } catch (exception) {
    const failure = failureFromException(exception);
    log("error", "api_call_failed", { call: label, code: failure.code });
    return { ok: false, failure };
  }
}
