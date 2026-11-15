import { ColumnChart, HorizontalBarChart } from "@/components/charts/bar-chart";
import { TimeSeriesChart } from "@/components/charts/line-chart";
import { ChartFrame, clipNote } from "@/components/dashboard/chart-frame";
import { Stat, StatRow } from "@/components/dashboard/stat";
import { ChartEmpty, ChartError } from "@/components/dashboard/states";
import type { ApiFailure } from "@/lib/api/failure";
import type { ReviewSummary, Scope } from "@/lib/api/types";
import { rangeAndStateLabels } from "@/lib/dashboard";
import type { SatisfactionFilters } from "@/lib/filters";
import {
  formatDays,
  formatPercent,
  formatScore,
  isSmallSample,
  SMALL_SAMPLE,
} from "@/lib/format/numbers";
import {
  byValueAscending,
  groupLabel,
  markPartialMonths,
  partialNote,
  reviewsN,
  scoreDatum,
  scoreDistribution,
  type GroupKind,
} from "@/lib/summaries";
import { chartQuery, reviewsSummary, type Query } from "@/server/marts";

export interface SatisfactionView {
  filters: SatisfactionFilters;
  resetHref: string;
  retryHref: string;
  clearNarrowestHref: string;
}

type SummaryQuery = Query<"/v1/reviews/summary">;

function labels(view: SatisfactionView): string[] {
  return [...rangeAndStateLabels(view.filters, view.filters.state), "Mature orders only"];
}

function fetchSummary(view: SatisfactionView, chartId: string) {
  const { filters } = view;
  return reviewsSummary(
    chartQuery<SummaryQuery>(chartId, {
      date_from: filters.from,
      date_to: filters.to,
      customer_state: filters.state ?? undefined,
    }),
  );
}

function failureBlock(view: SatisfactionView, failure: ApiFailure) {
  return <ChartError failure={failure} resetHref={view.resetHref} retryHref={view.retryHref} />;
}

function empty(view: SatisfactionView) {
  return (
    <ChartEmpty
      message="No reviews of mature orders match these filters."
      filters={labels(view)}
      clearHref={view.clearNarrowestHref}
    />
  );
}

function notesFor(scope: Scope | null, to: string, small: boolean, mark: string): string[] {
  const notes = [clipNote(scope, to)];
  if (small) notes.push(`${mark}: fewer than ${SMALL_SAMPLE} reviews.`);
  return notes.filter((x): x is string => x !== null);
}

function reviewTable(rows: ReviewSummary[], kind: GroupKind, firstLabel: string) {
  return {
    columns: [
      { key: "group", label: firstLabel },
      { key: "avg", label: "Average score", numeric: true },
      { key: "n", label: "Reviews", numeric: true },
      { key: "low", label: "1–2 stars", numeric: true },
      { key: "five", label: "5 stars", numeric: true },
    ],
    rows: rows.map((r) => ({
      group: groupLabel(kind, r.group),
      avg: formatScore(r.avg_score),
      n: r.reviews.toLocaleString("en-US"),
      low: formatPercent(r.share_score_1_2, 1),
      five: formatPercent(r.share_score_5, 1),
    })),
  };
}

export async function SatisfactionHeadline({ view }: { view: SatisfactionView }) {
  const chartId = "satisfaction-headline";
  const { result, request } = await fetchSummary(view, chartId);
  const row = result.ok ? result.data.data[0] : undefined;
  const scope = result.ok ? result.data.scope : null;
  const n = row ? reviewsN(row) : undefined;
  const small = row ? isSmallSample(row.reviews) : false;
  return (
    <ChartFrame
      chartId={chartId}
      title="Headline figures"
      requests={[request]}
      scope={scope}
      filtersApplied={labels(view)}
      notes={notesFor(scope, view.filters.to, false, "")}
      wide
    >
      {!result.ok ? (
        failureBlock(view, result.failure)
      ) : !row || row.reviews === 0 ? (
        empty(view)
      ) : (
        <StatRow label="Satisfaction headline figures">
          <Stat
            label="Average review score"
            value={`${formatScore(row.avg_score)} of 5`}
            nText={n}
            small={small}
          />
          <Stat
            label="Reviews with 1 or 2 stars"
            value={formatPercent(row.share_score_1_2, 1)}
            nText={n}
            small={small}
          />
          <Stat
            label="Reviews with 5 stars"
            value={formatPercent(row.share_score_5, 1)}
            nText={n}
            small={small}
          />
          <Stat
            label="Time to answer a review"
            value={formatDays(row.avg_answer_lag_days)}
            nText={n}
            small={small}
            note="Average, from review to answer"
          />
        </StatRow>
      )}
    </ChartFrame>
  );
}

export async function ScoreDistribution({ view }: { view: SatisfactionView }) {
  const chartId = "satisfaction-score-distribution";
  const { result, request } = await fetchSummary(view, chartId);
  const row = result.ok ? result.data.data[0] : undefined;
  const data = row && row.reviews > 0 ? scoreDistribution(row) : [];
  return (
    <ChartFrame
      chartId={chartId}
      title="Reviews by score"
      subtitle="Share of all reviews; the bar height is the count"
      requests={[request]}
      scope={result.ok ? result.data.scope : null}
      filtersApplied={labels(view)}
      table={{
        columns: [
          { key: "score", label: "Score" },
          { key: "n", label: "Reviews", numeric: true },
          { key: "share", label: "Share", numeric: true },
        ],
        rows: data.map((d) => ({ score: d.label, n: d.nText ?? "", share: d.display })),
      }}
    >
      {!result.ok ? (
        failureBlock(view, result.failure)
      ) : data.length === 0 ? (
        empty(view)
      ) : (
        <ColumnChart
          data={data}
          kind="count"
          description="Column chart of review counts for scores 1 to 5, labelled with each score's share."
        />
      )}
    </ChartFrame>
  );
}

export async function ScoreByMonth({ view }: { view: SatisfactionView }) {
  const chartId = "satisfaction-by-month";
  const { result, request } = await fetchSummary(view, chartId);
  const rows = result.ok ? result.data.data : [];
  const scope = result.ok ? result.data.scope : null;
  const data = markPartialMonths(
    rows.map((r) => scoreDatum(r, "month")),
    rows,
    scope,
  );
  return (
    <ChartFrame
      chartId={chartId}
      title="Average score by month of purchase"
      requests={[request]}
      scope={scope}
      filtersApplied={labels(view)}
      notes={[
        ...notesFor(
          scope,
          view.filters.to,
          data.some((d) => d.small),
          "Hollow ochre points",
        ),
        ...[partialNote(data)].filter((x): x is string => x !== null),
      ]}
      table={reviewTable(rows, "month", "Month")}
    >
      {!result.ok ? (
        failureBlock(view, result.failure)
      ) : data.length === 0 ? (
        empty(view)
      ) : (
        <TimeSeriesChart
          data={data}
          kind="score"
          fromZero={false}
          description={`Line chart of the average review score for ${data.length} months.`}
        />
      )}
    </ChartFrame>
  );
}

export async function ScoreByState({ view }: { view: SatisfactionView }) {
  const chartId = "satisfaction-by-state";
  const [{ result, request }, overall] = await Promise.all([
    fetchSummary(view, chartId),
    fetchSummary(view, "satisfaction-headline"),
  ]);
  const rows = result.ok ? result.data.data : [];
  const data = byValueAscending(rows.map((r) => scoreDatum(r, "state")));
  const scope = result.ok ? result.data.scope : null;
  const overallScore = overall.result.ok ? overall.result.data.data[0]?.avg_score : null;
  return (
    <ChartFrame
      chartId={chartId}
      title="Average score by customer state"
      subtitle="Lowest first"
      requests={[request]}
      scope={scope}
      filtersApplied={labels(view)}
      notes={notesFor(
        scope,
        view.filters.to,
        data.some((d) => d.small),
        "Hatched ochre bars",
      )}
      table={reviewTable(rows, "state", "Customer state")}
      wide
    >
      {!result.ok ? (
        failureBlock(view, result.failure)
      ) : data.length === 0 ? (
        empty(view)
      ) : (
        <HorizontalBarChart
          data={data}
          kind="score"
          reference={
            overallScore == null
              ? undefined
              : { value: overallScore, label: `All: ${formatScore(overallScore)}` }
          }
          description={`Bar chart of the average review score for ${data.length} customer states, lowest first.`}
        />
      )}
    </ChartFrame>
  );
}
