import Link from "next/link";

import { STATES, categoryLabel, type DateBounds } from "@/lib/filters";

import { FilterForm } from "./filter-form";
import { IgnoredFilters } from "./states";

const FIELD = "h-10 rounded-md border border-control bg-surface px-2 text-sm text-ink";
const LABEL = "flex min-w-0 flex-col gap-1 text-sm font-medium text-ink";

export interface FilterValues {
  from?: string;
  to?: string;
  state?: string | null;
  seller_state?: string | null;
  category?: string | null;
  grain?: string;
  min_orders?: number;
  sort?: string;
}

interface FilterBarProps {
  action: string;
  bounds: DateBounds | null;
  values: FilterValues;
  /** Which controls this page has; only filters its endpoints honour (decision 1). */
  fields: {
    dates?: boolean;
    state?: boolean;
    sellerState?: boolean;
    categories?: readonly string[] | null;
    grain?: boolean;
    minOrders?: boolean;
  };
  presets: { label: string; href: string; current: boolean }[];
  resetHref: string;
  ignored: string[];
  /** Hidden values to keep (e.g. sort on the sellers page). */
  keep?: Record<string, string>;
}

function StateSelect({
  name,
  label,
  value,
}: {
  name: string;
  label: string;
  value: string | null | undefined;
}) {
  return (
    <label className={LABEL}>
      {label}
      <select name={name} defaultValue={value ?? ""} className={FIELD}>
        <option value="">All states</option>
        {STATES.map(([code, stateName]) => (
          <option key={code} value={code}>
            {stateName} ({code})
          </option>
        ))}
      </select>
    </label>
  );
}

/** The filters for one page, shared by every chart on it, kept in the URL. */
export function FilterBar({
  action,
  bounds,
  values,
  fields,
  presets,
  resetHref,
  ignored,
  keep = {},
}: FilterBarProps) {
  return (
    <section aria-label="Filters" className="flex flex-col gap-3 rounded-md bg-surface p-4">
      <IgnoredFilters ignored={ignored} />
      {fields.dates && presets.length > 0 && (
        <nav aria-label="Date presets" className="flex flex-wrap gap-2">
          {presets.map((p) => (
            <Link
              key={p.label}
              href={p.href}
              scroll={false}
              aria-current={p.current ? "true" : undefined}
              className={`rounded-full border px-3 py-1 text-sm ${
                p.current
                  ? "border-brand bg-brand-wash font-semibold text-brand-strong"
                  : "border-control text-ink-secondary hover:text-ink"
              }`}
            >
              {p.label}
            </Link>
          ))}
        </nav>
      )}
      <FilterForm action={action}>
        <div className="grid grid-cols-1 gap-3 min-[420px]:grid-cols-2 lg:grid-cols-4">
          {fields.dates && bounds && (
            <>
              <label className={LABEL}>
                Orders from
                <input
                  type="date"
                  name="from"
                  min={bounds.start}
                  max={bounds.end}
                  defaultValue={values.from}
                  className={FIELD}
                />
              </label>
              <label className={LABEL}>
                Orders to
                <input
                  type="date"
                  name="to"
                  min={bounds.start}
                  max={bounds.end}
                  defaultValue={values.to}
                  className={FIELD}
                />
              </label>
            </>
          )}
          {fields.state && <StateSelect name="state" label="Customer state" value={values.state} />}
          {fields.sellerState && (
            <StateSelect name="seller_state" label="Seller state" value={values.seller_state} />
          )}
          {fields.categories !== undefined && (
            <label className={LABEL}>
              Category
              <select name="category" defaultValue={values.category ?? ""} className={FIELD}>
                <option value="">All categories</option>
                {(fields.categories ?? (values.category ? [values.category] : [])).map((c) => (
                  <option key={c} value={c}>
                    {categoryLabel(c)}
                  </option>
                ))}
              </select>
            </label>
          )}
          {fields.grain && (
            <label className={LABEL}>
              Time step
              <select name="grain" defaultValue={values.grain} className={FIELD}>
                <option value="month">Month</option>
                <option value="week">Week</option>
                <option value="day">Day</option>
              </select>
            </label>
          )}
          {fields.minOrders && (
            <label className={LABEL}>
              Minimum mature delivered orders
              <input
                type="number"
                name="min_orders"
                min={0}
                step={1}
                defaultValue={values.min_orders}
                className={FIELD}
              />
            </label>
          )}
        </div>
        {Object.entries(keep).map(([name, value]) => (
          <input key={name} type="hidden" name={name} value={value} />
        ))}
        <div className="flex items-center gap-4">
          <button
            type="submit"
            className="h-10 rounded-md bg-brand px-4 text-sm font-semibold text-surface hover:bg-brand-strong"
          >
            Apply filters
          </button>
          <Link href={resetHref} scroll={false} className="text-sm text-brand-strong underline">
            Reset
          </Link>
        </div>
      </FilterForm>
    </section>
  );
}
