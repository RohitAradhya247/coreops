/**
 * Numbers on screen (docs/plans/phase-3.md, section 5).
 *
 * Money arrives as exact decimal strings ("13312577.43"). Display and sums never go through a
 * float: strings become integer cents (BigInt), are added exactly, and are formatted from the
 * cents. Charts may use Number() for geometry only; labels use these functions.
 */

/** A rate or average resting on fewer cases than this is drawn hatched and labelled. */
export const SMALL_SAMPLE = 30;

const MONEY = /^(-)?(\d+)(?:\.(\d{1,2}))?$/;

/** "123.45" → 12345n. Throws on anything that isn't a plain decimal with at most 2 places. */
export function toCents(value: string): bigint {
  const match = value.trim().match(MONEY);
  if (!match) throw new Error(`Not a money amount: ${JSON.stringify(value)}`);
  const [, sign, whole, fraction = ""] = match;
  const cents = BigInt(whole) * BigInt(100) + BigInt(fraction.padEnd(2, "0"));
  return sign ? -cents : cents;
}

/** 12345n → "123.45" (the API's own format). */
export function fromCents(cents: bigint): string {
  const negative = cents < BigInt(0);
  const abs = negative ? -cents : cents;
  const whole = abs / BigInt(100);
  const fraction = (abs % BigInt(100)).toString().padStart(2, "0");
  return `${negative ? "-" : ""}${whole}.${fraction}`;
}

/** Exact sum of money strings. */
export function sumMoney(values: readonly string[]): string {
  return fromCents(values.reduce((total, v) => total + toCents(v), BigInt(0)));
}

/**
 * Σmoney / count, rounded half away from zero to the cent: the same rule as the API's
 * round(Σgmv / Σgmv_orders, 2) for AOV. null when count is 0.
 */
export function divideMoney(total: string, count: number): string | null {
  if (!Number.isInteger(count) || count <= 0) return null;
  const cents = toCents(total);
  const divisor = BigInt(count);
  const negative = cents < BigInt(0);
  const abs = negative ? -cents : cents;
  let quotient = abs / divisor;
  if ((abs % divisor) * BigInt(2) >= divisor) quotient += BigInt(1);
  return fromCents(negative ? -quotient : quotient);
}

/**
 * Headline average order value over a range: Σ gmv_brl ÷ Σ gmv_orders, in integer cents, rounded
 * half away from zero to the cent. The same rule as Postgres round(numeric, 2), which the API
 * uses per period. One function, shared by the Sales page and make trace-check
 * (scripts/headline-aov.mjs), so the check tests the code the page runs.
 */
export function headlineAov(rows: readonly { gmv_brl: string; gmv_orders: number }[]): {
  gmv: string;
  gmvOrders: number;
  aov: string | null;
} {
  const gmv = sumMoney(rows.map((r) => r.gmv_brl));
  const gmvOrders = rows.reduce((n, r) => n + r.gmv_orders, 0);
  return { gmv, gmvOrders, aov: divideMoney(gmv, gmvOrders) };
}

const GROUPED = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

/** "13312577.43" → "BRL 13,312,577.43". Exact: built from the cents, never a float. */
export function formatBRL(value: string): string {
  const cents = toCents(value);
  const negative = cents < BigInt(0);
  const [whole, fraction] = fromCents(negative ? -cents : cents).split(".");
  return `${negative ? "−" : ""}BRL ${GROUPED.format(BigInt(whole))}.${fraction}`;
}

const COMPACT = new Intl.NumberFormat("en-US", {
  notation: "compact",
  maximumFractionDigits: 1,
});

/** Axis labels only: 13312577.43 → "BRL 13.3M". Tooltips and tables use formatBRL. */
export function formatBRLCompact(value: number): string {
  return `BRL ${COMPACT.format(value)}`;
}

/** Plotting only: the string as a number. Never for labels or sums. */
export function moneyToNumber(value: string): number {
  return Number(value);
}

export function formatCount(value: number): string {
  return GROUPED.format(value);
}

/** 0.0707198 → "7.07%". null → "No data". */
export function formatPercent(rate: number | null, digits = 2): string {
  if (rate === null || !Number.isFinite(rate)) return "No data";
  return `${(rate * 100).toFixed(digits)}%`;
}

/** Days with one decimal: 13.1558 → "13.2 days". Negative stays signed (−12.1 days). */
export function formatDays(days: number | null): string {
  if (days === null || !Number.isFinite(days)) return "No data";
  const text = Math.abs(days).toFixed(1);
  return `${days < 0 ? "−" : ""}${text} days`;
}

/** Review score with two decimals: 4.0636 → "4.06". */
export function formatScore(score: number | null): string {
  if (score === null || !Number.isFinite(score)) return "No data";
  return score.toFixed(2);
}

/** "n = 83,852 delivered orders"; "n = 1 delivered order". */
export function formatN(n: number, singular: string, plural = `${singular}s`): string {
  return `n = ${formatCount(n)} ${n === 1 ? singular : plural}`;
}

export function isSmallSample(n: number): boolean {
  return n < SMALL_SAMPLE;
}
