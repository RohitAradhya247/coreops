import { HorizontalBarChart } from "@/components/charts/bar-chart";
import { MapWithBars } from "@/components/charts/map-with-bars";
import { TimeSeriesChart } from "@/components/charts/line-chart";
import { ChartFrame, clipNote } from "@/components/dashboard/chart-frame";
import { Stat, StatRow } from "@/components/dashboard/stat";
import { ChartEmpty, ChartError } from "@/components/dashboard/states";
import type { ApiFailure } from "@/lib/api/failure";
import type { DeliverySummary } from "@/lib/api/types";
import { rangeAndStateLabels } from "@/lib/dashboard";
import { stateLabel, type DeliveryFilters } from "@/lib/filters";
import { formatDays, formatPercent, isSmallSample, SMALL_SAMPLE } from "@/lib/format/numbers";
import {
  byValueDescending,
  deliveredN,
  formatVsEstimate,
  groupLabel,
  lateRateDatum,
  markPartialMonths,
  partialNote,
  worstRoutes,
  type GroupKind,
} from "@/lib/summaries";
import { chartQuery, deliveriesSummary, type Query } from "@/server/marts";

/** Every map says this: a big state isn't a big market. */
const MAP_NOTE = "Shaded by state; area doesn't reflect order volume.";

export interface DeliveryView {
  filters: DeliveryFilters;
  resetHref: string;
  retryHref: string;
  clearNarrowestHref: string;
}

type SummaryQuery = Query<"/v1/deliveries/summary">;

function labels(view: DeliveryView): string[] {
  const { filters } = view;
  return [
    ...rangeAndStateLabels(filters, filters.state),
    filters.sellerState ? `Seller state: ${stateLabel(filters.sellerState)}` : "All seller states",
    "Mature orders only",
  ];
}

function fetchSummary(view: DeliveryView, chartId: string) {
  const { filters } = view;
  return deliveriesSummary(
    chartQuery<SummaryQuery>(chartId, {
      date_from: filters.from,
      date_to: filters.to,
      customer_state: filters.state ?? undefined,
      seller_state: filters.sellerState ?? undefined,
    }),
  );
}

function failureBlock(view: DeliveryView, failure: ApiFailure) {
  return <ChartError failure={failure} resetHref={view.resetHref} retryHref={view.retryHref} />;
}

function empty(view: DeliveryView) {
  return (
    <ChartEmpty
      message="No mature, delivered orders match these filters."
      filters={labels(view)}
      clearHref={view.clearNarrowestHref}
    />
  );
}

function deliveryTable(rows: DeliverySummary[], kind: GroupKind, firstLabel: string) {
  return {
    columns: [
      { key: "group", label: firstLabel },
      { key: "late", label: "Late rate", numeric: true },
      { key: "n", label: "Delivered orders", numeric: true },
      { key: "avg", label: "Average days", numeric: true },
      { key: "p50", label: "Median days", numeric: true },
      { key: "p90", label: "90th percentile days", numeric: true },
    ],
    rows: rows.map((r) => ({
      group: groupLabel(kind, r.group),
      late: formatPercent(r.late_rate),
      n: r.delivered_orders.toLocaleString("en-US"),
      avg: formatDays(r.avg_delivery_days),
      p50: formatDays(r.p50_delivery_days),
      p90: formatDays(r.p90_delivery_days),
    })),
  };
}

export async function DeliveryHeadline({ view }: { view: DeliveryView }) {
  const chartId = "delivery-headline";
  const { result, request } = await fetchSummary(view, chartId);
  const row = result.ok ? result.data.data[0] : undefined;
  const n = row ? deliveredN(row) : undefined;
  const small = row ? isSmallSample(row.delivered_orders) : false;
  return (
    <ChartFrame
      chartId={chartId}
      title="Headline figures"
      requests={[request]}
      scope={result.ok ? result.data.scope : null}
      filtersApplied={labels(view)}
      notes={[clipNote(result.ok ? result.data.scope : null, view.filters.to)].filter(
        (x): x is string => x !== null,
      )}
      wide
    >
      {!result.ok ? (
        failureBlock(view, result.failure)
      ) : !row || row.delivered_orders === 0 ? (
        empty(view)
      ) : (
        <StatRow label="Delivery headline figures">
          <Stat
            label="Late deliveries"
            value={formatPercent(row.late_rate)}
            nText={n}
            small={small}
          />
          <Stat
            label="Average delivery time"
            value={formatDays(row.avg_delivery_days)}
            nText={n}
            small={small}
          />
          <Stat
            label="Median and 90th percentile"
            value={`${formatDays(row.p50_delivery_days)} median, ${formatDays(row.p90_delivery_days)} 90th percentile`}
            lines={[
              { label: "median", value: formatDays(row.p50_delivery_days) },
              { label: "90th percentile", value: formatDays(row.p90_delivery_days) },
            ]}
            nText={n}
            small={small}
          />
          <Stat
            label="Against the estimated date"
            value={formatVsEstimate(row.avg_days_vs_estimate)}
            nText={n}
            small={small}
            note="On average"
          />
        </StatRow>
      )}
    </ChartFrame>
  );
}

export async function LateByMonth({ view }: { view: DeliveryView }) {
  const chartId = "delivery-late-by-month";
  const { result, request } = await fetchSummary(view, chartId);
  const rows = result.ok ? result.data.data : [];
  const scope = result.ok ? result.data.scope : null;
  const data = markPartialMonths(
    rows.map((r) => lateRateDatum(r, "month")),
    rows,
    scope,
  );
  const notes = [clipNote(scope, view.filters.to), partialNote(data)];
  if (data.some((d) => d.small))
    notes.push(`Hollow ochre points: fewer than ${SMALL_SAMPLE} delivered orders.`);
  return (
    <ChartFrame
      chartId={chartId}
      title="Late deliveries by month of purchase"
      requests={[request]}
      scope={result.ok ? result.data.scope : null}
      filtersApplied={labels(view)}
      notes={notes.filter((x): x is string => x !== null)}
      table={deliveryTable(rows, "month", "Month")}
      wide
    >
      {!result.ok ? (
        failureBlock(view, result.failure)
      ) : data.length === 0 ? (
        empty(view)
      ) : (
        <TimeSeriesChart
          data={data}
          kind="percent"
          tone="negative"
          description={`Line chart of the late-delivery rate for ${data.length} months.`}
        />
      )}
    </ChartFrame>
  );
}

async function lateByGroup(
  view: DeliveryView,
  chartId: string,
  title: string,
  kind: GroupKind,
  firstLabel: string,
  pick?: (rows: DeliverySummary[]) => DeliverySummary[],
  withMap = false,
) {
  const [{ result, request }, overall] = await Promise.all([
    fetchSummary(view, chartId),
    fetchSummary(view, "delivery-headline"),
  ]);
  const rows = result.ok ? (pick ? pick(result.data.data) : result.data.data) : [];
  const data = byValueDescending(rows.map((r) => lateRateDatum(r, kind)));
  const overallRate = overall.result.ok ? overall.result.data.data[0]?.late_rate : null;
  const notes = [clipNote(result.ok ? result.data.scope : null, view.filters.to)];
  if (withMap) notes.push(MAP_NOTE);
  if (data.some((d) => d.small))
    notes.push(
      `Hatched ochre ${withMap ? "states and bars" : "bars"}: fewer than ${SMALL_SAMPLE} delivered orders.`,
    );
  const reference =
    overallRate == null
      ? undefined
      : { value: overallRate, label: `All: ${formatPercent(overallRate)}` };
  return (
    <ChartFrame
      chartId={chartId}
      alsoChartIds={withMap ? ["delivery-map"] : []}
      title={title}
      requests={[request]}
      scope={result.ok ? result.data.scope : null}
      filtersApplied={labels(view)}
      notes={notes.filter((x): x is string => x !== null)}
      table={deliveryTable(rows, kind, firstLabel)}
      wide={withMap}
    >
      {!result.ok ? (
        failureBlock(view, result.failure)
      ) : data.length === 0 ? (
        empty(view)
      ) : withMap ? (
        <MapWithBars
          data={rows
            .filter((r) => r.group)
            .map((r) => ({ ...lateRateDatum(r, kind), code: r.group as string }))}
          kind="percent"
          tone="negative"
          scale="linear"
          what="late-delivery rate"
          reference={reference}
        />
      ) : (
        <HorizontalBarChart
          data={data}
          kind="percent"
          tone="negative"
          reference={reference}
          description={`Bar chart of the late-delivery rate for ${data.length} ${firstLabel.toLowerCase()}s, highest first.`}
        />
      )}
    </ChartFrame>
  );
}

export function LateByCustomerState({ view }: { view: DeliveryView }) {
  return lateByGroup(
    view,
    "delivery-by-customer-state",
    "Late deliveries by customer state",
    "state",
    "Customer state",
    undefined,
    true,
  );
}

export function LateBySellerState({ view }: { view: DeliveryView }) {
  return lateByGroup(
    view,
    "delivery-by-seller-state",
    "Late deliveries by seller state",
    "state",
    "Seller state",
  );
}

export function WorstRoutes({ view }: { view: DeliveryView }) {
  return lateByGroup(
    view,
    "delivery-routes",
    `Routes with the most late deliveries (at least ${SMALL_SAMPLE} delivered orders)`,
    "route",
    "Route",
    (rows) => worstRoutes(rows, SMALL_SAMPLE, 15),
  );
}
