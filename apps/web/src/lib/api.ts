/**
 * Minimal typed client for the CoreOps API.
 *
 * The base URL is baked in at build time from NEXT_PUBLIC_API_URL (Next.js
 * inlines NEXT_PUBLIC_* variables). It is the URL as seen from the browser,
 * so in local docker-compose it is http://localhost:8001, not the service name.
 */

export const API_URL: string = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

export type ApiHealth = "ok" | "down";

interface HealthBody {
  status: string;
}

function isHealthBody(value: unknown): value is HealthBody {
  return (
    typeof value === "object" &&
    value !== null &&
    "status" in value &&
    typeof (value as { status: unknown }).status === "string"
  );
}

/** Call GET /health. Any network error, non-2xx status or bad body counts as "down". */
export async function fetchApiHealth(
  baseUrl: string = API_URL,
  fetchImpl: typeof fetch = fetch,
): Promise<ApiHealth> {
  try {
    const response = await fetchImpl(`${baseUrl}/health`, { cache: "no-store" });
    if (!response.ok) return "down";
    const body: unknown = await response.json();
    return isHealthBody(body) && body.status === "ok" ? "ok" : "down";
  } catch {
    return "down";
  }
}
