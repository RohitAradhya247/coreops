import type { ReactNode } from "react";

import { DataClock } from "@/components/shell/data-clock";
import type { ApiResult } from "@/lib/api/failure";
import type { MetaAsOf } from "@/lib/api/types";
import type { AppPage } from "@/lib/pages";

/** Title, one-line summary and the data clock: the same top on every dashboard. */
export function PageHeader({
  page,
  meta,
  children,
}: {
  page: AppPage;
  meta: ApiResult<MetaAsOf>;
  children?: ReactNode;
}) {
  return (
    <header className="flex flex-col gap-3 pb-6">
      <h1 className="text-3xl font-semibold tracking-tight text-ink sm:text-[2.5rem] sm:leading-tight">
        {page.title}
      </h1>
      <p className="max-w-[65ch] text-lg text-ink-secondary">{page.summary}</p>
      <DataClock meta={meta} />
      {children}
    </header>
  );
}
