import type { Metadata } from "next";
import { Suspense } from "react";

import { FilterBar } from "@/components/dashboard/filter-bar";
import { ChartError, ChartSkeleton } from "@/components/dashboard/states";
import { PageHeader } from "@/components/page/page-header";
import { dateDefaults, hrefWith } from "@/lib/dashboard";
import { datePresets, parseSalesFilters, type SearchParams } from "@/lib/filters";
import { pageById } from "@/lib/pages";
import { requirePage } from "@/server/auth";
import { getMeta } from "@/server/data";
import { chartQuery, salesByCategoryState } from "@/server/marts";

import {
  CategoryMonthHeatmap,
  GmvByCategory,
  GmvByState,
  GmvMap,
  GmvTrend,
  SalesHeadline,
  type SalesView,
} from "./sales-charts";

const page = pageById("sales");
export const metadata: Metadata = { title: page.title };

/** Category options: every category with sales in the core window (sales:read, like the page). */
async function categoryOptions(from: string, to: string): Promise<string[] | null> {
  const { result } = await salesByCategoryState(
    chartQuery("sales-by-category", { date_from: from, date_to: to }),
  );
  if (!result.ok) return null;
  return result.data.data
    .map((r) => r.category_en)
    .filter((c): c is string => typeof c === "string")
    .sort();
}

export default async function SalesPage({ searchParams }: { searchParams: Promise<SearchParams> }) {
  await requirePage("sales");
  const meta = await getMeta();
  if (!meta.ok) {
    return (
      <>
        <PageHeader page={page} meta={meta} />
        <ChartError failure={meta.failure} resetHref={page.path} retryHref={page.path} />
      </>
    );
  }
  const bounds = { start: meta.data.core_window_start, end: meta.data.core_window_end };
  const categories = await categoryOptions(bounds.start, bounds.end);
  const { filters, ignored } = parseSalesFilters(await searchParams, bounds, categories);
  const values = { ...filters };
  const defaults = { ...dateDefaults(bounds), grain: "month" };
  const href = (changes: Record<string, string | null>) =>
    hrefWith(page.path, values, changes, defaults);
  const view: SalesView = {
    filters,
    narrowed: filters.state !== null || filters.category !== null,
    hrefForRange: (r) => href({ from: r.from, to: r.to }),
    resetHref: page.path,
    retryHref: href({}),
    clearNarrowestHref: filters.category
      ? href({ category: null })
      : filters.state
        ? href({ state: null })
        : page.path,
  };
  // Keyed by the URL so changing a filter shows the skeletons again rather than stale charts.
  const key = href({});
  return (
    <>
      <PageHeader page={page} meta={meta} />
      <FilterBar
        action={page.path}
        bounds={bounds}
        values={filters}
        fields={{ dates: true, state: true, categories, grain: true }}
        presets={datePresets(bounds).map((p) => ({
          label: p.label,
          href: href({ from: p.from, to: p.to }),
          current: p.from === filters.from && p.to === filters.to,
        }))}
        resetHref={page.path}
        ignored={ignored}
      />
      <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-2" key={key}>
        <Suspense fallback={<ChartSkeleton label="headline figures" height={110} />}>
          <SalesHeadline view={view} />
        </Suspense>
        <Suspense fallback={<ChartSkeleton label="GMV over time" />}>
          <GmvTrend view={view} />
        </Suspense>
        <Suspense
          fallback={<ChartSkeleton label="GMV by customer state on the map" height={460} />}
        >
          <GmvMap view={view} />
        </Suspense>
        <Suspense fallback={<ChartSkeleton label="GMV by customer state" height={460} />}>
          <GmvByState view={view} />
        </Suspense>
        <Suspense fallback={<ChartSkeleton label="GMV by category" height={460} />}>
          <GmvByCategory view={view} wide />
        </Suspense>
        <Suspense fallback={<ChartSkeleton label="GMV by category and month" height={400} />}>
          <CategoryMonthHeatmap view={view} />
        </Suspense>
      </div>
    </>
  );
}
