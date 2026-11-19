import { HorizontalBarChart } from "@/components/charts/bar-chart";
import { Sparkline } from "@/components/charts/sparkline";
import { StateMap, type StateDatum } from "@/components/charts/state-map";
import { ChartFrame } from "@/components/dashboard/chart-frame";
import { KpiCard } from "@/components/dashboard/kpi-card";
import { ChartEmpty, ChartError } from "@/components/dashboard/states";
import type { Datum } from "@/components/charts/value-format";
import type { ApiFailure } from "@/lib/api/failure";
import type { DeliverySummary, MetaAsOf, ReviewSummary, SalesPoint } from "@/lib/api/types";
import { stateLabel } from "@/lib/filters";
import { formatMonth } from "@/lib/format/dates";
import {
  formatBRL,
  formatCount,
  formatDays,
  formatN,
  formatPercent,
  formatScore,
  isSmallSample,
  moneyToNumber,
} from "@/lib/format/numbers";
import {
  change,
  describePeriod,
  overviewPeriods,
  salesTotals,
  type Period,
  type PeriodPair,
} from "@/lib/overview";
import {
  byValueDescending,
  markPartialMonths,
  markPartialPeriods,
  partialNote,
} from "@/lib/summaries";
import {
  chartQuery,
  deliveriesSummary,
  reviewsSummary,
  salesByCategoryState,
  salesDaily,
} from "@/server/marts";

/** What every Overview card needs: the data clock and where "retry" and "reset" go. */
export interface OverviewView {
  meta: MetaAsOf;
  href: string;
}

const range = (p: Period) => ({ date_from: p.from, date_to: p.to });

function periodLabels(pair: PeriodPair, kind: "sales" | "outcome"): string[] {
  return [
    `Last 90 days: orders placed ${describePeriod(pair.current)}`,
    `Against: ${describePeriod(pair.previous)}`,
    kind === "sales"
      ? "Core window, all customer states"
      : "Mature orders only, all customer states",
  ];
}

function failed(view: OverviewView, failure: ApiFailure) {
  return <ChartError failure={failure} resetHref={view.href} retryHref={view.href} />;
}

function trendTable(data: Datum[], valueLabel: string, nLabel: string) {
  return {
    columns: [
      { key: "month", label: "Month" },
      { key: "value", label: valueLabel, numeric: true },
      { key: "n", label: nLabel, numeric: true },
    ],
    rows: data.map((d) => ({ month: d.label, value: d.display, n: d.nText ?? "" })),
  };
}

// ---- Sales cards (sales:read) ----

export async function SalesCards({ view }: { view: OverviewView }) {
  const { sales } = overviewPeriods(view.meta);
  const core = { date_from: view.meta.core_window_start, date_to: view.meta.core_window_end };
  const [now, before, trend] = await Promise.all([
    salesDaily(chartQuery("overview-sales-periods", range(sales.current))),
    salesDaily(chartQuery("overview-sales-periods", range(sales.previous))),
    salesDaily(chartQuery("overview-sales-trend", core)),
  ]);
  const requests = [now.request, before.request, trend.request];
  const filters = periodLabels(sales, "sales");
  const problem = !now.result.ok
    ? now.result.failure
    : !before.result.ok
      ? before.result.failure
      : null;
  if (problem) return <div className="lg:col-span-3">{failed(view, problem)}</div>;
  const a = salesTotals((now.result as { data: { data: SalesPoint[] } }).data.data);
  const b = salesTotals((before.result as { data: { data: SalesPoint[] } }).data.data);
  const rows = trend.result.ok ? trend.result.data.data : [];
  const months = (make: (r: SalesPoint) => Datum) =>
    markPartialPeriods(
      rows.map(make),
      rows.map((r) => r.period_start),
      "month",
      core.date_from,
      core.date_to,
    );
  const gmvTrend = months((r) => ({
    label: formatMonth(r.period_start),
    value: moneyToNumber(r.gmv_brl),
    display: formatBRL(r.gmv_brl),
    nText: formatN(r.orders, "order"),
  }));
  const ordersTrend = months((r) => ({
    label: formatMonth(r.period_start),
    value: r.orders,
    display: formatCount(r.orders),
  }));
  const spark = (data: Datum[], what: string) =>
    trend.result.ok ? (
      <Sparkline
        data={data}
        fromZero
        description={`Sparkline of ${what} by month over the core window, ${data.length} months.`}
      />
    ) : (
      failed(view, trend.result.failure)
    );
  const note = (data: Datum[]) => {
    const n = partialNote(data);
    return n ? [n] : [];
  };
  return (
    <>
      <KpiCard
        chartId="overview-sales-periods"
        alsoChartIds={["overview-sales-trend"]}
        title="Gross merchandise value"
        value={formatBRL(a.gmv)}
        previous={{ value: formatBRL(b.gmv) }}
        change={change("percent", a.gmv, b.gmv, null)}
        filtersApplied={filters}
        requests={requests}
        notes={note(gmvTrend)}
        table={trendTable(gmvTrend, "GMV", "Orders")}
        trend={spark(gmvTrend, "GMV")}
      />
      <KpiCard
        chartId="overview-sales-periods"
        alsoChartIds={["overview-sales-trend"]}
        title="Orders"
        value={formatCount(a.orders)}
        previous={{ value: formatCount(b.orders) }}
        change={change("percent", a.orders, b.orders, null)}
        filtersApplied={filters}
        requests={requests}
        notes={note(ordersTrend)}
        table={trendTable(ordersTrend, "Orders", "")}
        trend={spark(ordersTrend, "orders")}
      />
      <KpiCard
        chartId="overview-sales-periods"
        title="Average order value"
        value={a.aov === null ? "No data" : formatBRL(a.aov)}
        nText={formatN(a.gmvOrders, "order with GMV", "orders with GMV")}
        previous={{
          value: b.aov === null ? "No data" : formatBRL(b.aov),
          nText: formatN(b.gmvOrders, "order with GMV", "orders with GMV"),
        }}
        change={change("percent", a.aov, b.aov, null)}
        filtersApplied={filters}
        requests={[now.request, before.request]}
        notes={[
          "Computed per period as GMV ÷ orders with GMV, to the cent (the Sales page's rule).",
        ]}
        trend={null}
      />
    </>
  );
}

// ---- Delivery and review cards (summary:read, every role) ----

type Rows<T> = { data: { data: T[]; scope: import("@/lib/api/types").Scope } };

export async function OutcomeCards({
  view,
  withDeliveryDays,
  withReviewCount,
}: {
  view: OverviewView;
  withDeliveryDays: boolean;
  withReviewCount: boolean;
}) {
  const { outcome } = overviewPeriods(view.meta);
  const core = { date_from: view.meta.core_window_start, date_to: view.meta.core_window_end };
  const [dNow, dBefore, dTrend, rNow, rBefore, rTrend] = await Promise.all([
    deliveriesSummary(chartQuery("overview-delivery-periods", range(outcome.current))),
    deliveriesSummary(chartQuery("overview-delivery-periods", range(outcome.previous))),
    deliveriesSummary(chartQuery("overview-delivery-trend", core)),
    reviewsSummary(chartQuery("overview-review-periods", range(outcome.current))),
    reviewsSummary(chartQuery("overview-review-periods", range(outcome.previous))),
    reviewsSummary(chartQuery("overview-review-trend", core)),
  ]);
  const filters = periodLabels(outcome, "outcome");
  const cards = [];

  if (!dNow.result.ok || !dBefore.result.ok) {
    const f = !dNow.result.ok
      ? dNow.result.failure
      : (dBefore.result as { failure: ApiFailure }).failure;
    cards.push(<div key="d-error">{failed(view, f)}</div>);
  } else {
    const a = (dNow.result as Rows<DeliverySummary>).data.data[0];
    const b = (dBefore.result as Rows<DeliverySummary>).data.data[0];
    const trendRows = dTrend.result.ok ? dTrend.result.data.data : [];
    const trendScope = dTrend.result.ok ? dTrend.result.data.scope : null;
    const lateTrend = markPartialMonths(
      trendRows.map((r) => ({
        label: formatMonth(r.group ?? ""),
        value: r.late_rate,
        display: formatPercent(r.late_rate),
        nText: formatN(r.delivered_orders, "delivered order"),
        small: isSmallSample(r.delivered_orders),
      })),
      trendRows,
      trendScope,
    );
    const daysTrend = markPartialMonths(
      trendRows.map((r) => ({
        label: formatMonth(r.group ?? ""),
        value: r.avg_delivery_days,
        display: formatDays(r.avg_delivery_days),
        nText: formatN(r.delivered_orders, "delivered order"),
        small: isSmallSample(r.delivered_orders),
      })),
      trendRows,
      trendScope,
    );
    const requests = [dNow.request, dBefore.request, dTrend.request];
    const n = (row: DeliverySummary) => formatN(row.delivered_orders, "delivered order");
    const spark = (data: Datum[], what: string) =>
      dTrend.result.ok ? (
        <Sparkline
          data={data}
          tone="negative"
          description={`Sparkline of ${what} by month, counted to the maturity cut-off, ${data.length} months.`}
        />
      ) : (
        failed(view, dTrend.result.failure)
      );
    const note = (data: Datum[]) => {
      const p = partialNote(data);
      return p ? [p] : [];
    };
    cards.push(
      <KpiCard
        key="late"
        chartId="overview-delivery-periods"
        alsoChartIds={["overview-delivery-trend"]}
        title="Late deliveries"
        value={formatPercent(a.late_rate)}
        nText={n(a)}
        smallNow={isSmallSample(a.delivered_orders)}
        previous={{
          value: formatPercent(b.late_rate),
          nText: n(b),
          small: isSmallSample(b.delivered_orders),
        }}
        change={change("points", a.late_rate, b.late_rate, "down")}
        filtersApplied={filters}
        requests={requests}
        notes={note(lateTrend)}
        table={trendTable(lateTrend, "Late rate", "Delivered orders")}
        trend={spark(lateTrend, "the late delivery rate")}
      />,
    );
    if (withDeliveryDays) {
      cards.push(
        <KpiCard
          key="days"
          chartId="overview-delivery-periods"
          alsoChartIds={["overview-delivery-trend"]}
          title="Average delivery time"
          value={formatDays(a.avg_delivery_days)}
          nText={n(a)}
          smallNow={isSmallSample(a.delivered_orders)}
          previous={{ value: formatDays(b.avg_delivery_days), nText: n(b) }}
          change={change("difference", a.avg_delivery_days, b.avg_delivery_days, "down", " days")}
          filtersApplied={filters}
          requests={requests}
          notes={note(daysTrend)}
          table={trendTable(daysTrend, "Average days", "Delivered orders")}
          trend={spark(daysTrend, "average delivery days")}
        />,
      );
    }
  }

  if (!rNow.result.ok || !rBefore.result.ok) {
    const f = !rNow.result.ok
      ? rNow.result.failure
      : (rBefore.result as { failure: ApiFailure }).failure;
    cards.push(<div key="r-error">{failed(view, f)}</div>);
  } else {
    const a = (rNow.result as Rows<ReviewSummary>).data.data[0];
    const b = (rBefore.result as Rows<ReviewSummary>).data.data[0];
    const trendRows = rTrend.result.ok ? rTrend.result.data.data : [];
    const scoreTrend = markPartialMonths(
      trendRows.map((r) => ({
        label: formatMonth(r.group ?? ""),
        value: r.avg_score,
        display: formatScore(r.avg_score),
        nText: formatN(r.reviews, "review"),
        small: isSmallSample(r.reviews),
      })),
      trendRows,
      rTrend.result.ok ? rTrend.result.data.scope : null,
    );
    const requests = [rNow.request, rBefore.request, rTrend.request];
    const p = partialNote(scoreTrend);
    const spark = rTrend.result.ok ? (
      <Sparkline
        data={scoreTrend}
        description={`Sparkline of the average review score by month, counted to the maturity cut-off, ${scoreTrend.length} months.`}
      />
    ) : (
      failed(view, rTrend.result.failure)
    );
    cards.push(
      <KpiCard
        key="score"
        chartId="overview-review-periods"
        alsoChartIds={["overview-review-trend"]}
        title="Average review score"
        value={formatScore(a.avg_score)}
        nText={formatN(a.reviews, "review")}
        smallNow={isSmallSample(a.reviews)}
        previous={{ value: formatScore(b.avg_score), nText: formatN(b.reviews, "review") }}
        change={change("difference", a.avg_score, b.avg_score, "up", " points")}
        filtersApplied={filters}
        requests={requests}
        notes={p ? [p] : []}
        table={trendTable(scoreTrend, "Average score", "Reviews")}
        trend={spark}
      />,
    );
    if (withReviewCount) {
      cards.push(
        <KpiCard
          key="reviews"
          chartId="overview-review-periods"
          title="Reviews"
          value={formatCount(a.reviews)}
          previous={{ value: formatCount(b.reviews) }}
          change={change("percent", a.reviews, b.reviews, null)}
          filtersApplied={filters}
          requests={[rNow.request, rBefore.request]}
          notes={["Reviews of mature orders: the n behind the average score."]}
          trend={null}
        />,
      );
    }
  }
  return <>{cards}</>;
}

// ---- The state map, with the ranked bars beside it ----

/** The map and the same values as ranked bars: area on a map doesn't show volume, bars do. */
function MapWithBars({
  data,
  kind,
  tone,
  what,
}: {
  data: StateDatum[];
  kind: "brl" | "percent";
  tone: "sequential" | "negative";
  what: string;
}) {
  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <StateMap
        data={data}
        kind={kind}
        tone={tone}
        description={`Map of Brazil shading ${data.length} states by ${what}, on the scale in the legend; the table lists every value.`}
      />
      <HorizontalBarChart
        data={byValueDescending(data)}
        kind={kind}
        tone={tone === "negative" ? "negative" : "series"}
        description={`Bar chart of ${what} for ${data.length} states, largest first.`}
      />
    </div>
  );
}

export const MAP_NOTE = "Shaded by state; area doesn't reflect order volume.";

export async function OverviewMap({
  view,
  measure,
  switchLinks,
}: {
  view: OverviewView;
  measure: "gmv" | "late";
  switchLinks: React.ReactNode;
}) {
  const { sales, outcome } = overviewPeriods(view.meta);
  if (measure === "gmv") {
    const fetched = await salesByCategoryState(
      chartQuery("overview-map-gmv", range(sales.current)),
    );
    const rows = fetched.result.ok ? fetched.result.data.data : [];
    const data: StateDatum[] = rows
      .filter((r) => r.customer_state)
      .map((r) => ({
        code: r.customer_state as string,
        label: stateLabel(r.customer_state as string),
        value: moneyToNumber(r.gmv_brl),
        display: formatBRL(r.gmv_brl),
        nText: formatN(r.items, "item"),
      }));
    return (
      <ChartFrame
        chartId="overview-map-gmv"
        title="GMV by customer state"
        subtitle={`Last 90 days: ${describePeriod(sales.current)}`}
        requests={[fetched.request]}
        scope={fetched.result.ok ? fetched.result.data.scope : null}
        filtersApplied={[
          `Orders placed ${describePeriod(sales.current)}`,
          "Core window",
          "All categories",
        ]}
        notes={[MAP_NOTE]}
        table={{
          columns: [
            { key: "state", label: "Customer state" },
            { key: "gmv", label: "GMV", numeric: true },
            { key: "items", label: "Items", numeric: true },
          ],
          rows: data.map((d) => ({ state: d.label, gmv: d.display, items: d.nText ?? "" })),
        }}
        wide
      >
        {switchLinks}
        {!fetched.result.ok ? (
          failed(view, fetched.result.failure)
        ) : data.length === 0 ? (
          <ChartEmpty filters={[describePeriod(sales.current)]} clearHref={view.href} />
        ) : (
          <MapWithBars data={data} kind="brl" tone="sequential" what="GMV in the last 90 days" />
        )}
      </ChartFrame>
    );
  }
  const fetched = await deliveriesSummary(chartQuery("overview-map-late", range(outcome.current)));
  const rows = fetched.result.ok ? fetched.result.data.data : [];
  const data: StateDatum[] = rows
    .filter((r) => r.group)
    .map((r) => ({
      code: r.group as string,
      label: stateLabel(r.group as string),
      value: r.late_rate,
      display: formatPercent(r.late_rate),
      nText: formatN(r.delivered_orders, "delivered order"),
      nCount: r.delivered_orders,
      small: isSmallSample(r.delivered_orders),
    }));
  const notes = [MAP_NOTE];
  if (data.some((d) => d.small)) notes.push("Hatched states: fewer than 30 delivered orders.");
  return (
    <ChartFrame
      chartId="overview-map-late"
      title="Late deliveries by customer state"
      subtitle={`Last 90 days of mature orders: ${describePeriod(outcome.current)}`}
      requests={[fetched.request]}
      scope={fetched.result.ok ? fetched.result.data.scope : null}
      filtersApplied={[`Orders placed ${describePeriod(outcome.current)}`, "Mature orders only"]}
      notes={notes}
      table={{
        columns: [
          { key: "state", label: "Customer state" },
          { key: "rate", label: "Late rate", numeric: true },
          { key: "n", label: "Delivered orders", numeric: true },
        ],
        rows: data.map((d) => ({ state: d.label, rate: d.display, n: d.nText ?? "" })),
      }}
      wide
    >
      {switchLinks}
      {!fetched.result.ok ? (
        failed(view, fetched.result.failure)
      ) : data.length === 0 ? (
        <ChartEmpty filters={[describePeriod(outcome.current)]} clearHref={view.href} />
      ) : (
        <MapWithBars
          data={data}
          kind="percent"
          tone="negative"
          what="late delivery rate in the last 90 days of mature orders"
        />
      )}
    </ChartFrame>
  );
}
