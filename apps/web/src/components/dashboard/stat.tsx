interface StatProps {
  label: string;
  /** Exact formatted value ("7.07%", "BRL 13,312,577.43"), or "No data". */
  value: string;
  /** "n = 83,852 delivered orders"; every rate and average shows one. */
  nText?: string;
  small?: boolean;
  /** Why a figure isn't shown, or how it was computed. */
  note?: string;
}

/** A headline figure. The n sits right under the value in the same quiet treatment everywhere. */
export function Stat({ label, value, nText, small = false, note }: StatProps) {
  return (
    <div className="flex min-w-0 flex-col gap-1" data-stat={label}>
      <dt className="text-sm text-ink-secondary">{label}</dt>
      <dd className="text-[1.75rem] leading-tight font-semibold tracking-tight text-ink">
        {value}
      </dd>
      {nText && (
        <dd className="text-sm text-ink-muted">
          {nText}
          {small && <span className="ml-2 text-caution-text">Small sample</span>}
        </dd>
      )}
      {note && <dd className="text-sm text-ink-muted">{note}</dd>}
    </div>
  );
}

/** A row of headline figures that wraps on narrow screens. */
export function StatRow({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <dl
      aria-label={label}
      className="grid grid-cols-1 gap-x-8 gap-y-5 py-6 min-[420px]:grid-cols-2 lg:grid-cols-4"
    >
      {children}
    </dl>
  );
}
