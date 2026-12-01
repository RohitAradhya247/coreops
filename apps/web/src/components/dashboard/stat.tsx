import { Children, type ReactNode } from "react";

interface StatProps {
  label: string;
  /** Exact formatted value ("7.07%", "BRL 13,312,577.43"), or "No data". */
  value: string;
  /**
   * Two related values shown as two labelled lines instead of one string (median and 90th
   * percentile), so a long pair never has to squeeze onto one line.
   */
  lines?: { label: string; value: string }[];
  /** "n = 83,852 delivered orders"; every rate and average shows one. */
  nText?: string;
  small?: boolean;
  /** Why a figure isn't shown, or how it was computed. */
  note?: string;
  /** Extra content under the figure (Overview: previous period, change, sparkline). */
  children?: ReactNode;
}

// The figure's size comes from --co-figure-size, which the row (or card) sets from its own
// width in container units, so four figures fit one row at 1024 px. A figure wraps only at a
// space ("BRL" / "13,312,577.43"), never inside a number; layout.spec.ts checks at five widths.
const FIGURE =
  "text-[length:var(--co-figure-size,2rem)] leading-tight font-semibold tracking-[-0.02em] text-ink";

/** A headline figure. The n sits right under the value in the same quiet treatment everywhere. */
export function Stat({ label, value, lines, nText, small = false, note, children }: StatProps) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5" data-stat={label}>
      <dt className="text-sm text-ink-secondary">{label}</dt>
      {lines ? (
        <dd className="flex flex-col gap-0.5" data-stat-value>
          {/* Screen readers get the one-line value; the two lines are for the eye. */}
          <span aria-hidden className="flex flex-col gap-0.5">
            {lines.map((line) => (
              <span key={line.label} className="flex flex-wrap items-baseline gap-x-2">
                <span className={FIGURE}>{line.value}</span>
                <span className="text-sm text-ink-muted">{line.label}</span>
              </span>
            ))}
          </span>
          <span className="sr-only">{value}</span>
        </dd>
      ) : (
        <dd className={FIGURE} data-stat-value>
          {value}
        </dd>
      )}
      {nText && (
        <dd className="text-sm text-ink-muted">
          {nText}
          {small && <span className="ml-2 text-caution-text">Small sample</span>}
        </dd>
      )}
      {note && <dd className="text-sm text-ink-muted">{note}</dd>}
      {children}
    </div>
  );
}

/**
 * Grid columns by how many figures there are (Rohit's review, 2026-12-01): four sit in one row
 * from 1024 px (lg) and two by two below; no figure is ever alone on a row. The figure size
 * scales with the row's width (cqi), so it fits four across or two across.
 */
const LAYOUT: Record<number, string> = {
  1: "grid-cols-1 [--co-figure-size:clamp(1.5rem,6cqi,2rem)]",
  2: "grid-cols-2 [--co-figure-size:clamp(1.125rem,6cqi,2rem)]",
  3: "grid-cols-1 sm:grid-cols-3 [--co-figure-size:clamp(1.25rem,4cqi,2rem)]",
  4: "grid-cols-2 lg:grid-cols-4 [--co-figure-size:clamp(1.125rem,6cqi,2rem)] lg:[--co-figure-size:clamp(1.125rem,2.4cqi,2rem)]",
};

/** A row of headline figures, never overlapping and never one alone on a row. */
export function StatRow({ label, children }: { label: string; children: ReactNode }) {
  const count = Children.toArray(children).filter(Boolean).length;
  const layout =
    LAYOUT[count] ??
    "grid-cols-[repeat(auto-fit,minmax(min(100%,14rem),1fr))] [--co-figure-size:clamp(1.25rem,3cqi,2rem)]";
  return (
    <div className="@container">
      <dl aria-label={label} className={`grid gap-x-6 gap-y-6 py-2 ${layout}`}>
        {children}
      </dl>
    </div>
  );
}
