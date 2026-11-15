/**
 * Typed access to the chart registry (charts.json). Every chart takes its endpoint and fixed
 * parameters from here, so the code and docs/dashboards/traceability.md can't disagree.
 */

import type { PageId } from "@/lib/pages";

import registry from "./charts.json";

export interface ChartSpec {
  id: string;
  page: PageId;
  title: string;
  endpoint: string;
  fixed: Record<string, string | number>;
  /** URL filter → API parameter. */
  filters: Record<string, string>;
  when: string | null;
  mart: string;
  columns: string[];
  web: string;
  sql: string;
}

export const CHARTS = registry.charts as unknown as ChartSpec[];

export function chartSpec(id: string): ChartSpec {
  const spec = CHARTS.find((c) => c.id === id);
  if (!spec) throw new Error(`No chart ${id} in charts.json`);
  return spec;
}

/** "GET /v1/sales/daily?window=core&grain=month" — what the Source panel shows (no token). */
export function requestLine(
  endpoint: string,
  query: Record<string, string | number | null | undefined>,
): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== null && value !== undefined && value !== "") params.set(key, String(value));
  }
  const text = params.toString();
  return `GET ${endpoint}${text ? `?${text}` : ""}`;
}
