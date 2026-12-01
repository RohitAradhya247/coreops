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
  const items = [
    { label: "Data as of", value: formatDay(m.as_of_date), extra: null },
    {
      label: "Delivery and review figures count orders up to",
      value: formatDay(m.outcome_mature_through),
      extra: `${m.outcome_maturity_days}-day maturity`,
    },
    {
      label: "Core window",
      value: `${formatDay(m.core_window_start)} to ${formatDay(m.core_window_end)}`,
      extra: null,
    },
  ];
  // A legend strip, like a map's: ruled cells side by side, stacked on phones.
  return (
    <dl
      aria-label="About this data"
      className="grid grid-cols-1 border-y border-rule text-sm sm:grid-cols-[auto_minmax(0,1fr)_auto] sm:divide-x sm:divide-rule"
    >
      {items.map((it) => (
        <div key={it.label} className="flex flex-col gap-0.5 py-2.5 sm:px-5 sm:first:pl-0">
          <dt className="text-xs text-ink-muted">{it.label}</dt>
          <dd className="font-semibold text-ink">
            {it.value}
            {it.extra && <span className="font-normal text-ink-secondary"> ({it.extra})</span>}
          </dd>
        </div>
      ))}
    </dl>
  );
}
