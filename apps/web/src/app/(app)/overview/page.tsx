import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { ChartError, ChartSkeleton } from "@/components/dashboard/states";
import { PageHeader } from "@/components/page/page-header";
import type { SearchParams } from "@/lib/filters";
import { pageById } from "@/lib/pages";
import { hasPermission, requirePage } from "@/server/auth";
import { getMeta } from "@/server/data";

import { OutcomeCards, OverviewMap, SalesCards, type OverviewView } from "./overview-cards";

const page = pageById("overview");
export const metadata: Metadata = { title: page.title };

const CARDS = "grid grid-cols-[repeat(auto-fit,minmax(min(100%,17rem),1fr))] gap-5";

/**
 * Overview (docs/plans/phase-4.5.md, section 3): the last 90 days against the 90 before, for
 * the figures this role can see, and a state map. Every role lands here after sign-in.
 */
export default async function OverviewPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const session = await requirePage("overview");
  const meta = await getMeta();
  if (!meta.ok) {
    return (
      <>
        <PageHeader page={page} meta={meta} />
        <ChartError failure={meta.failure} resetHref={page.path} retryHref={page.path} />
      </>
    );
  }
  const canSales = hasPermission(session, "sales:read");
  const asked = (await searchParams).measure;
  const measure = canSales && asked !== "late" ? "gmv" : "late";
  const view: OverviewView = { meta: meta.data, href: page.path };
  const switchLinks = canSales && (
    <nav aria-label="Map measure" className="mb-3 flex gap-2">
      {(
        [
          ["gmv", "GMV"],
          ["late", "Late deliveries"],
        ] as const
      ).map(([value, label]) => (
        <Link
          key={value}
          href={value === "gmv" ? page.path : `${page.path}?measure=late`}
          scroll={false}
          aria-current={measure === value ? "true" : undefined}
          className={`rounded-full border px-3 py-1 text-sm ${
            measure === value
              ? "border-brand bg-brand-wash font-semibold text-brand-strong"
              : "border-control text-ink-secondary hover:text-ink"
          }`}
        >
          {label}
        </Link>
      ))}
    </nav>
  );
  return (
    <>
      <PageHeader page={page} meta={meta} />
      <div className="mt-6 flex flex-col gap-8">
        {canSales && (
          <section aria-labelledby="sales-cards-title" className="flex flex-col gap-3">
            <h2 id="sales-cards-title" className="text-xl font-semibold text-ink">
              Sales
            </h2>
            <div className={CARDS}>
              <Suspense fallback={<ChartSkeleton label="sales figures" height={220} />}>
                <SalesCards view={view} />
              </Suspense>
            </div>
          </section>
        )}
        <section aria-labelledby="outcome-cards-title" className="flex flex-col gap-3">
          <h2 id="outcome-cards-title" className="text-xl font-semibold text-ink">
            Deliveries and reviews
          </h2>
          <div className={CARDS}>
            <Suspense fallback={<ChartSkeleton label="delivery and review figures" height={220} />}>
              <OutcomeCards view={view} withDeliveryDays={!canSales} withReviewCount={!canSales} />
            </Suspense>
          </div>
        </section>
        <Suspense key={measure} fallback={<ChartSkeleton label="state map" height={420} />}>
          <OverviewMap view={view} measure={measure} switchLinks={switchLinks} />
        </Suspense>
      </div>
    </>
  );
}
