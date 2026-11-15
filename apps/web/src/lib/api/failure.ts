/**
 * One type for everything that can go wrong calling the API, so pages and charts handle errors
 * the same way (docs/plans/phase-3.md, section 7). Pure: no server or browser APIs.
 */

export type FailureKind =
  | "unauthorized" // 401: expired, tampered, deactivated user, role changed
  | "forbidden" // 403: the role lacks the permission
  | "too_many_rows" // 422 too_many_rows: the 1,000-row cap on unpaged results
  | "validation" // 422 other: a parameter the API refused
  | "rate_limited" // 429: login rate limit
  | "marts_unavailable" // 503 marts_unavailable: marts not built yet
  | "unavailable" // 503 other, timeout, network error
  | "not_found" // 404
  | "unknown"; // anything else

export interface ApiFailure {
  kind: FailureKind;
  status: number | null;
  /** The API's error code, when it sent one. */
  code: string | null;
  message: string;
  /** X-Request-ID, for support. */
  requestId: string | null;
  /** Seconds, from Retry-After (429). */
  retryAfterSeconds: number | null;
  /** too_many_rows only: the row count the API reported. */
  rows: number | null;
}

interface ErrorBody {
  error?: { code?: unknown; message?: unknown; request_id?: unknown };
}

function readErrorBody(body: unknown): {
  code: string | null;
  message: string | null;
  requestId: string | null;
} {
  const error = (body as ErrorBody | null)?.error;
  if (typeof error !== "object" || error === null)
    return { code: null, message: null, requestId: null };
  return {
    code: typeof error.code === "string" ? error.code : null,
    message: typeof error.message === "string" ? error.message : null,
    requestId: typeof error.request_id === "string" ? error.request_id : null,
  };
}

/** "This query returns 1,245 rows; the limit is 1,000. ..." → 1245. */
export function rowsFromMessage(message: string | null): number | null {
  const match = message?.match(/returns ([\d,]+) rows/);
  return match ? Number(match[1].replaceAll(",", "")) : null;
}

function parseRetryAfter(value: string | null): number | null {
  if (value === null || !/^\d+$/.test(value.trim())) return null;
  return Number(value.trim());
}

function kindFor(status: number, code: string | null): FailureKind {
  if (status === 401) return "unauthorized";
  if (status === 403) return "forbidden";
  if (status === 404) return "not_found";
  if (status === 422) return code === "too_many_rows" ? "too_many_rows" : "validation";
  if (status === 429) return "rate_limited";
  if (status === 503) return code === "marts_unavailable" ? "marts_unavailable" : "unavailable";
  if (status >= 500) return "unavailable";
  return "unknown";
}

/** Map a non-2xx API response to an ApiFailure. */
export function failureFromResponse(
  status: number,
  body: unknown,
  headers: { get(name: string): string | null },
): ApiFailure {
  const { code, message, requestId } = readErrorBody(body);
  const kind = kindFor(status, code);
  return {
    kind,
    status,
    code,
    message: message ?? `The API answered ${status}.`,
    requestId: requestId ?? headers.get("x-request-id"),
    retryAfterSeconds: parseRetryAfter(headers.get("retry-after")),
    rows: kind === "too_many_rows" ? rowsFromMessage(message) : null,
  };
}

/** A timeout or network error: the API never answered. */
export function failureFromException(error: unknown): ApiFailure {
  // DOMException isn't an Error subclass everywhere, so read the name off any object.
  const name =
    typeof error === "object" && error !== null ? (error as { name?: unknown }).name : null;
  const timedOut = name === "TimeoutError" || name === "AbortError";
  return {
    kind: "unavailable",
    status: null,
    code: timedOut ? "timeout" : "network_error",
    message: timedOut ? "The API took too long to answer." : "The API could not be reached.",
    requestId: null,
    retryAfterSeconds: null,
    rows: null,
  };
}

export type ApiResult<T> = { ok: true; data: T } | { ok: false; failure: ApiFailure };
