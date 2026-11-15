import "server-only";

import { cache } from "react";

import type { ApiResult } from "@/lib/api/failure";
import type { paths } from "@/lib/api/schema";
import { chartSpec, requestLine } from "@/lib/trace/registry";

import { settle } from "./api";
import { apiForRequest, handleUnauthorized } from "./auth";

/**
 * One typed function per mart endpoint the dashboards read. Each call is made once per request
 * (two charts asking the same thing share it), a 401 sends the user to sign in, and every
 * result carries the request line the chart's Source panel shows.
 */

export type Query<P extends keyof paths> = NonNullable<
  paths[P] extends { get: { parameters: { query?: infer Q } } } ? Q : never
>;
type Body<P extends keyof paths> = paths[P] extends {
  get: { responses: { 200: { content: { "application/json": infer B } } } };
}
  ? B
  : never;

export interface Fetched<T> {
  result: ApiResult<T>;
  request: string;
}

/** The registry's fixed parameters for a chart, plus the filter-driven ones. */
export function chartQuery<Q>(chartId: string, params: Partial<Q>): Q {
  const spec = chartSpec(chartId);
  const query: Record<string, unknown> = { ...spec.fixed };
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined) query[key] = value;
  }
  return query as Q;
}

function endpointFetcher<
  P extends
    | "/v1/sales/daily"
    | "/v1/sales/by-category-state"
    | "/v1/deliveries/summary"
    | "/v1/reviews/summary"
    | "/v1/sellers",
>(path: P) {
  const byKey = cache(async (key: string): Promise<Fetched<Body<P>>> => {
    const query = JSON.parse(key) as Record<string, string | number>;
    const api = await apiForRequest();
    // openapi-fetch checks the path; the query was built against Query<P> by the caller.
    const call = (
      api.GET as (
        p: string,
        init: object,
      ) => Promise<{ data?: Body<P>; error?: unknown; response: Response }>
    )(path, { params: { query } });
    const result = await settle(call, path);
    if (!result.ok) await handleUnauthorized(result.failure);
    return { result, request: requestLine(path, query) };
  });
  return (query: Query<P>): Promise<Fetched<Body<P>>> =>
    byKey(stableKey(query as Record<string, unknown>));
}

/** Same parameters in any order → same key, so React's cache dedupes them. */
function stableKey(query: Record<string, unknown>): string {
  const entries = Object.entries(query)
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .sort(([a], [b]) => a.localeCompare(b));
  return JSON.stringify(Object.fromEntries(entries));
}

export const salesDaily = endpointFetcher("/v1/sales/daily");
export const salesByCategoryState = endpointFetcher("/v1/sales/by-category-state");
export const deliveriesSummary = endpointFetcher("/v1/deliveries/summary");
export const reviewsSummary = endpointFetcher("/v1/reviews/summary");
export const sellers = endpointFetcher("/v1/sellers");
