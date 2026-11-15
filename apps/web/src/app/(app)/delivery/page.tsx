import type { Metadata } from "next";
import { Suspense } from "react";

import { FilterBar } from "@/components/dashboard/filter-bar";
import { ChartError, ChartSkeleton } from "@/components/dashboard/states";
import { PageHeader } from "@/components/page/page-header";
import { dateDefaults, hrefWith } from "@/lib/dashboard";
import { datePresets, parseDeliveryFilters, type SearchParams } from "@/lib/filters";
import { pageById } from "@/lib/pages";
import { requirePage } from "@/server/auth";
import { getMeta } from "@/server/data";

import {
  DeliveryHeadline,
  LateByCustomerState,
  LateByMonth,
  LateBySellerState,
  WorstRoutes,
  type DeliveryView,
} from "./delivery-charts";

const page = pageById("delivery");
export const metadata: Metadata = { title: page.title };

export default async function DeliveryPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  await requirePage("delivery");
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
  const { filters, ignored } = parseDeliveryFilters(await searchParams, bounds);
  const values = {
    from: filters.from,
    to: filters.to,
    state: filters.state,
    seller_state: filters.sellerState,
  };
  const href = (changes: Record<string, string | null>) =>
    hrefWith(page.path, values, changes, dateDefaults(bounds));
  const view: DeliveryView = {
    filters,
    resetHref: page.path,
    retryHref: href({}),
    clearNarrowestHref: filters.sellerState
      ? href({ seller_state: null })
      : filters.state
        ? href({ state: null })
        : page.path,
  };
  return (
    <>
      <PageHeader page={page} meta={meta} />
      <FilterBar
        action={page.path}
        bounds={bounds}
        values={values}
        fields={{ dates: true, state: true, sellerState: true }}
        presets={datePresets(bounds).map((p) => ({
          label: p.label,
          href: href({ from: p.from, to: p.to }),
          current: p.from === filters.from && p.to === filters.to,
        }))}
        resetHref={page.path}
        ignored={ignored}
      />
      <div className="mt-8 grid grid-cols-1 gap-x-10 gap-y-10 lg:grid-cols-2" key={href({})}>
        <Suspense fallback={<ChartSkeleton label="headline figures" height={110} />}>
          <DeliveryHeadline view={view} />
        </Suspense>
        <Suspense fallback={<ChartSkeleton label="late deliveries by month" />}>
          <LateByMonth view={view} />
        </Suspense>
        <Suspense
          fallback={<ChartSkeleton label="late deliveries by customer state" height={600} />}
        >
          <LateByCustomerState view={view} />
        </Suspense>
        <Suspense fallback={<ChartSkeleton label="late deliveries by seller state" height={600} />}>
          <LateBySellerState view={view} />
        </Suspense>
        <Suspense
          fallback={<ChartSkeleton label="routes with the most late deliveries" height={420} />}
        >
          <WorstRoutes view={view} />
        </Suspense>
      </div>
    </>
  );
}
