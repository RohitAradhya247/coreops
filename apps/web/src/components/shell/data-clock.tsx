import type { ApiResult } from "@/lib/api/failure";
import type { MetaAsOf } from "@/lib/api/types";
import { formatDay } from "@/lib/format/dates";

/**
 * The data clock, on every page: which day the data stops, and which orders delivery and
 * review figures count. Read from /v1/meta/as-of on every request, never hard-coded.
 */
export function DataClock({ meta }: { meta: ApiResult<MetaAsOf> }) {
  if (!meta.ok) {
    const missing = meta.failure.kind === "marts_unavailable";
    return (
      <p role="status" className="text-sm text-caution-text">
        {missing
          ? "The data hasn't been loaded yet, so there is no as-of date."
          : "The as-of date couldn't be loaded."}
      </p>
    );
  }
  const m = meta.data;
  return (
    <dl
      aria-label="About this data"
      className="flex flex-wrap gap-x-6 gap-y-1 text-sm text-ink-secondary"
    >
      <div>
        <dt className="inline">Data as of</dt>
        <dd className="ml-1.5 inline font-semibold text-ink">{formatDay(m.as_of_date)}</dd>
      </div>
      <div>
        <dt className="inline">Delivery and review figures count orders up to</dt>
        <dd className="ml-1.5 inline font-semibold text-ink">
          {formatDay(m.outcome_mature_through)}
          <span className="font-normal text-ink-secondary">
            {" "}
            ({m.outcome_maturity_days}-day maturity)
          </span>
        </dd>
      </div>
      <div>
        <dt className="inline">Core window</dt>
        <dd className="ml-1.5 inline text-ink">
          {formatDay(m.core_window_start)} to {formatDay(m.core_window_end)}
        </dd>
      </div>
    </dl>
  );
}
