"use client";

import { useEffect, useState } from "react";

import { fetchApiHealth, type ApiHealth } from "@/lib/api";

type Status = ApiHealth | "checking";

const LABELS: Record<Status, string> = {
  checking: "Checking API…",
  ok: "API online",
  down: "API unreachable",
};

const DOT_COLORS: Record<Status, string> = {
  checking: "bg-muted-foreground",
  ok: "bg-emerald-500",
  down: "bg-red-500",
};

/** Badge that calls the API's /health endpoint from the browser and shows the result. */
export function ApiStatus() {
  const [status, setStatus] = useState<Status>("checking");

  useEffect(() => {
    let cancelled = false;
    fetchApiHealth().then((result) => {
      if (!cancelled) setStatus(result);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <span
      role="status"
      data-status={status}
      className="inline-flex items-center gap-2 rounded-full border px-3 py-1 text-sm"
    >
      <span className={`size-2 rounded-full ${DOT_COLORS[status]}`} aria-hidden />
      {LABELS[status]}
    </span>
  );
}
