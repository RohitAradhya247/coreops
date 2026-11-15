"use client";

import { useEffect, useState, useSyncExternalStore } from "react";

import { loginUrl } from "@/lib/pages";

/** Warn this long before the session ends. */
export const WARNING_MS = 2 * 60 * 1000;

type Phase = "active" | "warning";

const noSubscription = () => () => {};

function clockTime(ms: number): string {
  return new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" }).format(ms);
}

/**
 * "Session ends at 14:32". Gets only the expiry time, never the token. Two minutes before, a
 * polite live region announces it; at expiry it goes to sign-in and back to this view after.
 */
export function SessionTimer({ expiresAt }: { expiresAt: number | null }) {
  const [phase, setPhase] = useState<Phase>("active");
  // Formatted only in the browser: the server's time zone isn't the reader's.
  const inBrowser = useSyncExternalStore(
    noSubscription,
    () => true,
    () => false,
  );

  useEffect(() => {
    if (expiresAt === null) return;
    const now = Date.now();
    const timers = [
      window.setTimeout(() => setPhase("warning"), Math.max(0, expiresAt - WARNING_MS - now)),
      window.setTimeout(
        () => {
          const here = `${window.location.pathname}${window.location.search}`;
          window.location.assign(loginUrl("expired", here));
        },
        Math.max(0, expiresAt - now),
      ),
    ];
    return () => timers.forEach((t) => window.clearTimeout(t));
  }, [expiresAt]);

  if (expiresAt === null) return null;
  return (
    <p className="text-sm text-ink-muted">
      Session ends at{" "}
      <time dateTime={new Date(expiresAt).toISOString()}>
        {inBrowser ? clockTime(expiresAt) : "…"}
      </time>
      <span role="status" aria-live="polite" className="block text-caution-text">
        {phase === "warning"
          ? "Your session ends in under 2 minutes. Sign in again to keep working."
          : ""}
      </span>
    </p>
  );
}
