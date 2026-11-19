import { HorizontalBarChart } from "@/components/charts/bar-chart";
import { HeatmapChart } from "@/components/charts/heatmap-chart";
import { StateMap, type StateDatum } from "@/components/charts/state-map";
import { TimeSeriesChart } from "@/components/charts/line-chart";
import { ChartFrame } from "@/components/dashboard/chart-frame";
import { Stat, StatRow } from "@/components/dashboard/stat";
import { ChartEmpty, ChartError } from "@/components/dashboard/states";
import type { ApiFailure } from "@/lib/api/failure";
import { categoryFilterLabel, narrowOptions, rangeAndStateLabels } from "@/lib/dashboard";
import type { DateRange, SalesFilters } from "@/lib/filters";
import { formatBRL, formatCount, formatN, moneyToNumber } from "@/lib/format/numbers";
import { fetchMonthKeyed } from "@/lib/row-cap";
import { markPartialPeriods, partialNote } from "@/lib/summaries";
import { chartQuery, salesByCategoryState, salesDaily, type Query } from "@/server/marts";

import {
  categoryMonthHeatmap,
  categoryName,
  ordersNote,
  stateName,
  topWithOther,
  totalsFromCategoryState,
  totalsFromDaily,
  trendFromCategoryState,
  trendFromDaily,
} from "./sales-data";

/** What every sales chart needs from the page: the filters and the links it may offer. */
export interface SalesView {
  filters: SalesFilters;
  /** A state or category is set: the daily mart can't filter, so the category/state mart is used. */
  narrowed: boolean;
  hrefForRange: (range: DateRange) => string;
  resetHref: string;
  retryHref: string;
  clearNarrowestHref: string;
}

type CategoryStateQuery = Query<"/v1/sales/by-category-state">;

function labels(view: SalesView): string[] {
  return [
    ...rangeAndStateLabels(view.filters, view.filters.state),
    categoryFilterLabel(view.filters.category),
  ];
}

function categoryStateParams(
  view: SalesView,
  range: DateRange = view.filters,
): Partial<CategoryStateQuery> {
  return {
    date_from: range.from,
    date_to: range.to,
    customer_state: view.filters.state ?? undefined,
    category: view.filters.category ?? undefined,
  };
}

function failureBlock(view: SalesView, failure: ApiFailure) {
  return (
    <ChartError
      failure={failure}
      narrow={narrowOptions(view.filters, view.hrefForRange)}
      resetHref={view.resetHref}
      retryHref={view.retryHref}
    />
  );
}

function empty(view: SalesView) {
  return <ChartEmpty filters={labels(view)} clearHref={view.clearNarrowestHref} />;
}

export async function SalesHeadline({ view }: { view: SalesView }) {
  const { filters } = view;
  const chartId = view.narrowed ? "sales-headline-filtered" : "sales-headline";
  const fetched = view.narrowed
    ? await salesByCategoryState(chartQuery<CategoryStateQuery>(chartId, categoryStateParams(view)))
    : await salesDaily(chartQuery(chartId, { date_from: filters.from, date_to: filters.to }));
  const { result } = fetched;
  let body;
  if (!result.ok) body = failureBlock(view, result.failure);
  else {
    const totals = view.narrowed
      ? totalsFromCategoryState(result.data.data as Parameters<typeof totalsFromCategoryState>[0])
      : totalsFromDaily(result.data.data as Parameters<typeof totalsFromDaily>[0]);
    const noOrders =
      "Not available with a state or category filter: the category/state mart has no order count.";
    body =
      totals.items === 0 ? (
        empty(view)
      ) : (
        <StatRow label="Sales headline figures">
          <Stat
            label="Gross merchandise value"
            value={formatBRL(totals.gmv)}
            nText={`${formatCount(totals.items)} items`}
          />
          <Stat
            label="Orders"
            value={totals.orders === null ? "—" : formatCount(totals.orders)}
            note={totals.orders === null ? noOrders : ordersNote(totals.orders, totals.gmvOrders)}
          />
          <Stat
            label="Average order value"
            value={totals.aov === null ? "—" : formatBRL(totals.aov)}
            nText={
              totals.gmvOrders === null
                ? undefined
                : formatN(totals.gmvOrders, "order with GMV", "orders with GMV")
            }
            note={totals.gmvOrders === null ? noOrders : undefined}
          />
          <Stat label="Items sold" value={formatCount(totals.items)} />
        </StatRow>
      );
  }
  return (
    <ChartFrame
      chartId={chartId}
      title="Headline figures"
      requests={[fetched.request]}
      scope={result.ok ? result.data.scope : null}
      filtersApplied={labels(view)}
      wide
    >
      {body}
    </ChartFrame>
  );
}

export async function GmvTrend({ view }: { view: SalesView }) {
  const { filters } = view;
  const chartId = view.narrowed ? "sales-gmv-trend-filtered" : "sales-gmv-trend";
  const fetched = view.narrowed
    ? await salesByCategoryState(chartQuery<CategoryStateQuery>(chartId, categoryStateParams(view)))
    : await salesDaily(
        chartQuery(chartId, { date_from: filters.from, date_to: filters.to, grain: filters.grain }),
      );
  const { result } = fetched;
  const grain = view.narrowed ? "month" : filters.grain;
  const rows = result.ok
    ? (result.data.data as { period_start?: string; month_start?: string | null }[])
    : [];
  const unmarked = !result.ok
    ? []
    : view.narrowed
      ? trendFromCategoryState(result.data.data as Parameters<typeof trendFromCategoryState>[0])
      : trendFromDaily(result.data.data as Parameters<typeof trendFromDaily>[0], filters.grain);
  // Periods the range cuts (e.g. Aug 2018, which ends on 19 Aug) are drawn hollow and named.
  const starts = rows
    .filter((r) => !view.narrowed || r.month_start)
    .map((r) => r.period_start ?? r.month_start);
  const data = markPartialPeriods(unmarked, starts, grain, filters.from, filters.to);
  const grainNote =
    view.narrowed && filters.grain !== "month"
      ? ["Monthly: with a state or category filter the data comes by month only."]
      : [];
  const partial = partialNote(data, grain);
  if (partial) grainNote.push(partial);
  return (
    <ChartFrame
      chartId={chartId}
      title="GMV over time"
      subtitle={view.narrowed ? "By month" : `By ${filters.grain}`}
      requests={[fetched.request]}
      scope={result.ok ? result.data.scope : null}
      filtersApplied={labels(view)}
      notes={grainNote}
      table={{
        columns: [
          { key: "period", label: "Period" },
          { key: "gmv", label: "GMV", numeric: true },
          { key: "n", label: view.narrowed ? "Items" : "Orders", numeric: true },
        ],
        rows: data.map((d) => ({ period: d.label, gmv: d.display, n: d.nText ?? "" })),
      }}
      wide
    >
      {!result.ok ? (
        failureBlock(view, result.failure)
      ) : data.length === 0 ? (
        empty(view)
      ) : (
        <TimeSeriesChart
          data={data}
          kind="brl"
          description={`Line chart of GMV by ${view.narrowed ? "month" : filters.grain}, ${data.length} points.`}
        />
      )}
    </ChartFrame>
  );
}

async function categoryStateBars(
  view: SalesView,
  chartId: string,
  title: string,
  mode: "category" | "state",
  wide = false,
) {
  const fetched = await salesByCategoryState(
    chartQuery<CategoryStateQuery>(chartId, categoryStateParams(view)),
  );
  const { result } = fetched;
  const rows = result.ok ? result.data.data : [];
  const data =
    mode === "category"
      ? topWithOther(rows, 15, categoryName, "All other categories")
      : topWithOther(rows, 27, stateName, "Other states");
  return (
    <ChartFrame
      chartId={chartId}
      title={title}
      requests={[fetched.request]}
      scope={result.ok ? result.data.scope : null}
      filtersApplied={labels(view)}
      wide={wide}
      table={{
        columns: [
          { key: "name", label: mode === "category" ? "Category" : "Customer state" },
          { key: "gmv", label: "GMV", numeric: true },
          { key: "items", label: "Items", numeric: true },
        ],
        rows: data.map((d) => ({ name: d.label, gmv: d.display, items: d.nText ?? "" })),
      }}
    >
      {!result.ok ? (
        failureBlock(view, result.failure)
      ) : data.length === 0 ? (
        empty(view)
      ) : (
        <HorizontalBarChart
          data={data}
          kind="brl"
          description={`Bar chart of GMV for ${data.length} ${mode === "category" ? "categories" : "states"}, largest first.`}
        />
      )}
    </ChartFrame>
  );
}

export function GmvByCategory({ view, wide = false }: { view: SalesView; wide?: boolean }) {
  return categoryStateBars(view, "sales-by-category", "GMV by category", "category", wide);
}

export function GmvByState({ view }: { view: SalesView }) {
  return categoryStateBars(view, "sales-by-state", "GMV by customer state", "state");
}

export async function CategoryMonthHeatmap({ view }: { view: SalesView }) {
  const chartId = "sales-category-month";
  const requests: string[] = [];
  const result = await fetchMonthKeyed(
    view.filters,
    async (range) => {
      const fetched = await salesByCategoryState(
        chartQuery<CategoryStateQuery>(chartId, categoryStateParams(view, range)),
      );
      requests.push(fetched.request);
      return fetched.result.ok ? { ok: true, data: fetched.result.data.data } : fetched.result;
    },
    "years",
  );
  const heat = result.ok ? categoryMonthHeatmap(result.data.rows, 10) : null;
  const notes =
    result.ok && result.data.ranges.length > 1
      ? [
          `Requested in ${result.data.ranges.length} parts (the API returns at most 1,000 rows per request) and joined; no month is split between parts.`,
        ]
      : [];
  return (
    <ChartFrame
      chartId={chartId}
      title="GMV by category and month"
      subtitle="The 10 categories with the most GMV in the range"
      requests={requests}
      filtersApplied={labels(view)}
      notes={notes}
      table={
        heat && {
          columns: [
            { key: "category", label: "Category" },
            ...heat.xLabels.map((m, i) => ({ key: String(i), label: m, numeric: true })),
          ],
          rows: heat.yLabels.map((label, y) => ({
            category: label,
            ...Object.fromEntries(
              heat.cells.filter((c) => c.y === y).map((c) => [String(c.x), c.display]),
            ),
          })),
        }
      }
      wide
    >
      {!result.ok ? (
        failureBlock(view, result.failure)
      ) : heat === null || heat.cells.length === 0 ? (
        empty(view)
      ) : (
        <HeatmapChart
          xLabels={heat.xLabels}
          yLabels={heat.yLabels}
          cells={heat.cells}
          kind="brl"
          description={`Heatmap of GMV for ${heat.yLabels.length} categories over ${heat.xLabels.length} months; darker is more GMV.`}
        />
      )}
    </ChartFrame>
  );
}

/** Every map says this: a big state isn't a big market. */
export const MAP_NOTE = "Shaded by state; area doesn't reflect order volume.";

/** GMV by customer state as a map, beside the ranked bars of the same rows (sales-by-state). */
export async function GmvMap({ view }: { view: SalesView }) {
  const chartId = "sales-map";
  const fetched = await salesByCategoryState(
    chartQuery<CategoryStateQuery>(chartId, categoryStateParams(view)),
  );
  const { result } = fetched;
  const data: StateDatum[] = (result.ok ? result.data.data : [])
    .filter((r) => r.customer_state)
    .map((r) => ({
      code: r.customer_state as string,
      label: stateName(r),
      value: moneyToNumber(r.gmv_brl),
      display: formatBRL(r.gmv_brl),
      nText: formatN(r.items, "item"),
    }));
  return (
    <ChartFrame
      chartId={chartId}
      title="GMV by customer state on the map"
      requests={[fetched.request]}
      scope={result.ok ? result.data.scope : null}
      filtersApplied={labels(view)}
      notes={[MAP_NOTE, "The ranked bars beside this map show the same values."]}
      table={{
        columns: [
          { key: "name", label: "Customer state" },
          { key: "gmv", label: "GMV", numeric: true },
          { key: "items", label: "Items", numeric: true },
        ],
        rows: data.map((d) => ({ name: d.label, gmv: d.display, items: d.nText ?? "" })),
      }}
    >
      {!result.ok ? (
        failureBlock(view, result.failure)
      ) : data.length === 0 ? (
        empty(view)
      ) : (
        <StateMap
          data={data}
          kind="brl"
          description={`Map of Brazil shading ${data.length} states by GMV, on the scale in the legend; the table lists every value.`}
        />
      )}
    </ChartFrame>
  );
}
