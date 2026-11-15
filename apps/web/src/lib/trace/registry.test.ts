import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { PAGES } from "@/lib/pages";

import { CHARTS, chartSpec, requestLine } from "./registry";

const spec = JSON.parse(
  readFileSync(path.resolve(process.cwd(), "../../docs/api/openapi.json"), "utf8"),
) as {
  paths: Record<string, { get?: { parameters?: { name: string; in: string }[] } }>;
};

describe("chart registry", () => {
  it("has unique ids on known pages", () => {
    expect(new Set(CHARTS.map((c) => c.id)).size).toBe(CHARTS.length);
    const pageIds = PAGES.map((p) => p.id as string);
    for (const chart of CHARTS) expect(pageIds).toContain(chart.page);
  });

  it.each(CHARTS.map((c) => [c.id, c] as const))(
    "%s calls an endpoint and parameters the API has",
    (_, chart) => {
      const operation = spec.paths[chart.endpoint]?.get;
      expect(operation, `${chart.endpoint} is not in docs/api/openapi.json`).toBeDefined();
      const names = new Set(
        (operation?.parameters ?? []).filter((p) => p.in === "query").map((p) => p.name),
      );
      for (const key of Object.keys(chart.fixed))
        expect(names, `${chart.id}: ${key}`).toContain(key);
      for (const param of Object.values(chart.filters)) {
        const name = param.split(" ")[0];
        expect(names, `${chart.id}: ${name}`).toContain(name);
      }
    },
  );

  it("documents a mart and SQL for every chart", () => {
    for (const chart of CHARTS) {
      expect(chart.mart).toMatch(/^marts\./);
      expect(chart.sql).toMatch(/FROM marts\./);
    }
  });

  it("formats request lines", () => {
    expect(requestLine("/v1/sales/daily", { window: "core", grain: "month", category: null })).toBe(
      "GET /v1/sales/daily?window=core&grain=month",
    );
    expect(() => chartSpec("nope")).toThrow();
  });
});
