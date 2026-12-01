import Link from "next/link";

import { ScatterChart } from "@/components/charts/scatter-chart";
import { ChartFrame } from "@/components/dashboard/chart-frame";
import { ChartEmpty, ChartError } from "@/components/dashboard/states";
import type { ApiFailure } from "@/lib/api/failure";
import type { SellerRecord } from "@/lib/api/types";
import { stateLabel, type SellerFilters, type SellerSort } from "@/lib/filters";
import {
  formatBRL,
  formatCount,
  formatDays,
  formatN,
  formatPercent,
  formatScore,
  moneyToNumber,
} from "@/lib/format/numbers";
import { chartQuery, sellers, type Query } from "@/server/marts";

export const PAGE_SIZE = 50;

export interface SellersView {
  filters: SellerFilters;
  hrefFor: (changes: Record<string, string | number | null>) => string;
  resetHref: string;
  retryHref: string;
}

type SellersQuery = Query<"/v1/sellers">;

function labels(view: SellersView): string[] {
  const { filters } = view;
  return [
    filters.sellerState ? `Seller state: ${stateLabel(filters.sellerState)}` : "All seller states",
    `At least ${formatCount(filters.minOrders)} mature delivered orders`,
    "Whole core window (dates don't apply to seller metrics)",
  ];
}

function failureBlock(view: SellersView, failure: ApiFailure) {
  return <ChartError failure={failure} resetHref={view.resetHref} retryHref={view.retryHref} />;
}

const shortId = (id: string) => `${id.slice(0, 8)}…`;

function place(s: SellerRecord): string {
  const city = s.seller_city
    ? s.seller_city.replace(/\b\w/g, (c) => c.toUpperCase())
    : "Unknown city";
  return `${city}, ${s.seller_state ?? "?"}`;
}

const SORTABLE: { key: string; label: string; desc: SellerSort; asc: SellerSort | null }[] = [
  { key: "gmv", label: "GMV", desc: "-gmv_brl", asc: null },
  { key: "late", label: "Late rate", desc: "-late_rate", asc: "late_rate" },
  { key: "score", label: "Review score", desc: "-avg_review_score", asc: "avg_review_score" },
];

function SortHeader({ view, column }: { view: SellersView; column: (typeof SORTABLE)[number] }) {
  const { sort } = view.filters;
  const active = sort === column.desc ? "descending" : sort === column.asc ? "ascending" : "none";
  const next = active === "descending" && column.asc ? column.asc : column.desc;
  return (
    <th
      scope="col"
      aria-sort={active}
      className="border-b border-rule px-3 py-2 text-right font-semibold text-ink"
    >
      <Link
        href={view.hrefFor({ sort: next, page: null })}
        scroll={false}
        className="text-brand-strong underline-offset-4 hover:underline"
      >
        {column.label}
        <span aria-hidden>
          {" "}
          {active === "descending" ? "↓" : active === "ascending" ? "↑" : ""}
        </span>
      </Link>
    </th>
  );
}

function SellerTable({ view, rows }: { view: SellersView; rows: SellerRecord[] }) {
  const cell = "px-3 py-1.5 text-right text-ink-secondary";
  return (
    <div
      className="overflow-x-auto rounded-control border border-rule bg-surface"
      tabIndex={0}
      role="region"
      aria-label="Sellers table"
    >
      <table className="w-full min-w-[760px] border-collapse text-sm">
        <caption className="sr-only">Sellers, {formatCount(rows.length)} on this page</caption>
        <thead>
          <tr>
            <th
              scope="col"
              className="border-b border-rule px-3 py-2 text-left font-semibold text-ink"
            >
              Seller
            </th>
            <SortHeader view={view} column={SORTABLE[0]} />
            <th
              scope="col"
              className="border-b border-rule px-3 py-2 text-right font-semibold text-ink"
            >
              Orders
            </th>
            <SortHeader view={view} column={SORTABLE[1]} />
            <th
              scope="col"
              className="border-b border-rule px-3 py-2 text-right font-semibold text-ink"
            >
              Average delivery
            </th>
            <SortHeader view={view} column={SORTABLE[2]} />
          </tr>
        </thead>
        <tbody>
          {rows.map((s) => (
            <tr key={s.seller_id} className="odd:bg-paper/60">
              <th scope="row" className="px-3 py-1.5 text-left font-normal text-ink">
                <code title={s.seller_id}>{shortId(s.seller_id)}</code>
                <span className="block text-xs text-ink-muted">{place(s)}</span>
              </th>
              <td className={cell}>{formatBRL(s.gmv_brl)}</td>
              <td className={cell}>{formatCount(s.core_orders)}</td>
              <td className={cell}>
                {formatPercent(s.late_rate, 1)}
                <span className="block text-xs text-ink-muted">
                  {formatN(s.mature_delivered_orders, "delivered order")}
                </span>
              </td>
              <td className={cell}>{formatDays(s.avg_delivery_days)}</td>
              <td className={cell}>
                {formatScore(s.avg_review_score)}
                <span className="block text-xs text-ink-muted">
                  {formatN(s.mature_reviews, "review")}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Pager({ view, total }: { view: SellersView; total: number }) {
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const { page } = view.filters;
  const first = (page - 1) * PAGE_SIZE + 1;
  const last = Math.min(total, page * PAGE_SIZE);
  return (
    <nav aria-label="Seller pages" className="flex flex-wrap items-center gap-4 text-sm">
      <span className="text-ink-secondary">
        {formatCount(first)}–{formatCount(last)} of {formatCount(total)} sellers · page {page} of{" "}
        {pages}
      </span>
      {page > 1 && (
        <Link
          href={view.hrefFor({ page: page - 1 === 1 ? null : page - 1 })}
          scroll={false}
          className="text-brand-strong underline"
        >
          Previous page
        </Link>
      )}
      {page < pages && (
        <Link
          href={view.hrefFor({ page: page + 1 })}
          scroll={false}
          className="text-brand-strong underline"
        >
          Next page
        </Link>
      )}
    </nav>
  );
}

export async function SellersTable({ view }: { view: SellersView }) {
  const chartId = "sellers-table";
  const { filters } = view;
  const { result, request } = await sellers(
    chartQuery<SellersQuery>(chartId, {
      state: filters.sellerState ?? undefined,
      min_mature_delivered_orders: filters.minOrders,
      sort: filters.sort,
      offset: (filters.page - 1) * PAGE_SIZE,
    }),
  );
  let body;
  if (!result.ok) body = failureBlock(view, result.failure);
  else if (result.data.data.length === 0) {
    const pastEnd = result.data.page.total > 0;
    body = (
      <ChartEmpty
        message={pastEnd ? "There are no sellers on this page." : "No sellers match these filters."}
        filters={labels(view)}
        clearHref={pastEnd ? view.hrefFor({ page: null }) : view.resetHref}
      />
    );
  } else {
    body = (
      <div className="flex flex-col gap-3">
        <SellerTable view={view} rows={result.data.data} />
        <Pager view={view} total={result.data.page.total} />
      </div>
    );
  }
  return (
    <ChartFrame
      chartId={chartId}
      title="Sellers"
      subtitle="GMV and orders over the core window; late rate and review score over mature orders"
      requests={[request]}
      filtersApplied={labels(view)}
      wide
    >
      {body}
    </ChartFrame>
  );
}

export async function SellersScatter({ view }: { view: SellersView }) {
  const chartId = "sellers-scatter";
  const { filters } = view;
  const { result, request } = await sellers(
    chartQuery<SellersQuery>(chartId, {
      state: filters.sellerState ?? undefined,
      min_mature_delivered_orders: filters.minOrders,
    }),
  );
  const rows = result.ok
    ? result.data.data.filter((s) => s.late_rate !== null && s.avg_review_score !== null)
    : [];
  const points = rows.map((s) => ({
    x: s.late_rate as number,
    y: s.avg_review_score as number,
    size: moneyToNumber(s.gmv_brl),
    lines: [
      `Seller ${shortId(s.seller_id)} (${place(s)})`,
      `Late rate ${formatPercent(s.late_rate, 1)} (${formatN(s.mature_delivered_orders, "delivered order")})`,
      `Review score ${formatScore(s.avg_review_score)} (${formatN(s.mature_reviews, "review")})`,
      `GMV ${formatBRL(s.gmv_brl)}`,
    ],
  }));
  const total = result.ok ? result.data.page.total : 0;
  return (
    <ChartFrame
      chartId={chartId}
      title="Late deliveries against review score"
      subtitle={`The ${formatCount(rows.length)} largest sellers by GMV${total > rows.length ? ` of ${formatCount(total)}` : ""}; dot area follows GMV`}
      requests={[request]}
      filtersApplied={labels(view)}
      table={{
        columns: [
          { key: "seller", label: "Seller" },
          { key: "late", label: "Late rate", numeric: true },
          { key: "score", label: "Review score", numeric: true },
          { key: "gmv", label: "GMV", numeric: true },
        ],
        rows: rows.map((s) => ({
          seller: `${shortId(s.seller_id)} ${place(s)}`,
          late: `${formatPercent(s.late_rate, 1)} (${formatN(s.mature_delivered_orders, "order")})`,
          score: `${formatScore(s.avg_review_score)} (${formatN(s.mature_reviews, "review")})`,
          gmv: formatBRL(s.gmv_brl),
        })),
      }}
      wide
    >
      {!result.ok ? (
        failureBlock(view, result.failure)
      ) : points.length === 0 ? (
        <ChartEmpty
          message="No sellers match these filters."
          filters={labels(view)}
          clearHref={view.resetHref}
        />
      ) : (
        <ScatterChart
          points={points}
          xKind="percent"
          yKind="score"
          xName="Late rate"
          yName="Average review score"
          description={`Scatter plot of ${points.length} sellers: late-delivery rate across, average review score up.`}
        />
      )}
    </ChartFrame>
  );
}
