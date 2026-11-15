import type { Metadata } from "next";
import { Suspense } from "react";

import { FilterBar } from "@/components/dashboard/filter-bar";
import { ChartSkeleton } from "@/components/dashboard/states";
import { PageHeader } from "@/components/page/page-header";
import { hrefWith } from "@/lib/dashboard";
import { DEFAULT_MIN_ORDERS, parseSellerFilters, type SearchParams } from "@/lib/filters";
import { pageById } from "@/lib/pages";
import { requirePage } from "@/server/auth";
import { getMeta } from "@/server/data";

import { SellersScatter, SellersTable, type SellersView } from "./sellers-charts";

const page = pageById("sellers");
export const metadata: Metadata = { title: page.title };

const DEFAULTS = { min_orders: DEFAULT_MIN_ORDERS, sort: "-gmv_brl", page: 1 };

export default async function SellersPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  await requirePage("sellers");
  const meta = await getMeta();
  const { filters, ignored } = parseSellerFilters(await searchParams);
  const values = {
    seller_state: filters.sellerState,
    min_orders: filters.minOrders,
    sort: filters.sort,
    page: filters.page,
  };
  const hrefFor = (changes: Record<string, string | number | null>) =>
    hrefWith(page.path, values, changes, DEFAULTS);
  const view: SellersView = { filters, hrefFor, resetHref: page.path, retryHref: hrefFor({}) };
  return (
    <>
      <PageHeader page={page} meta={meta}>
        <p className="max-w-[65ch] text-sm text-ink-secondary">
          Seller figures cover the whole core window, so this page has no date filter. Sellers with
          fewer mature delivered orders than the minimum are left out, because their rates rest on
          too few orders.
        </p>
      </PageHeader>
      <FilterBar
        action={page.path}
        bounds={null}
        values={values}
        fields={{ sellerState: true, minOrders: true }}
        presets={[]}
        resetHref={page.path}
        ignored={ignored}
        keep={filters.sort === DEFAULTS.sort ? {} : { sort: filters.sort }}
      />
      <div className="mt-8 grid grid-cols-1 gap-y-10" key={hrefFor({})}>
        <Suspense fallback={<ChartSkeleton label="sellers" height={600} />}>
          <SellersTable view={view} />
        </Suspense>
        <Suspense
          fallback={<ChartSkeleton label="late deliveries against review score" height={380} />}
        >
          <SellersScatter view={view} />
        </Suspense>
      </div>
    </>
  );
}
