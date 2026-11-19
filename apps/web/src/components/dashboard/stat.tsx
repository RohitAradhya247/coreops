import type { ReactNode } from "react";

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

// Fluid size: about 24 px on a phone up to 32 px on a wide screen. The figure may wrap at a
// space and never overflows its cell (layout.spec.ts checks both at five widths).
const FIGURE =
  "text-[clamp(1.5rem,1.15rem+1vw,2rem)] leading-tight font-semibold tracking-[-0.02em] text-ink [overflow-wrap:anywhere]";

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

/** A row of headline figures: as many columns as fit at 14rem or more, never overlapping. */
export function StatRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <dl
      aria-label={label}
      className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,14rem),1fr))] gap-x-10 gap-y-6 py-2"
    >
      {children}
    </dl>
  );
}
