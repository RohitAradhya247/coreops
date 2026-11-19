"use client";

import * as echarts from "echarts/core";
import { useMemo } from "react";

import shapes from "@/lib/geo/brazil-states.json";
import type { ChartColors } from "@/lib/theme/tokens";

import { EChart, escapeHtml } from "./echart";
import { axisLabel, tooltipLines, type Datum, type ValueKind } from "./value-format";
import { useChartTheme } from "./use-chart-theme";

// The 27 UF outlines ship in the bundle (src/lib/geo/README.md): no request to draw the map.
const MAP_NAME = "coreops-brazil";
let registered = false;
function ensureMap() {
  if (registered) return;
  echarts.registerMap(MAP_NAME, shapes as unknown as Parameters<typeof echarts.registerMap>[1]);
  registered = true;
}

/** One state's value; `code` is the UF code ("SP"), the shapes' `code` property. */
export interface StateDatum extends Datum {
  code: string;
}

interface StateMapProps {
  data: StateDatum[];
  kind: ValueKind;
  /** "negative" for measures where more is worse (late rate). */
  tone?: "sequential" | "negative";
  description: string;
}

const hatch = (C: ChartColors) => ({
  symbol: "rect",
  dashArrayX: [1, 0],
  dashArrayY: [3, 3],
  rotation: Math.PI / 4,
  color: C.surface,
});

/**
 * A choropleth of Brazil's states. Colour comes from a validated one-hue ramp; states under 30
 * cases are hatched and say "Small sample" in the tooltip; states with no value are drawn in the
 * panel colour, hatched, and say "No data". The panel's table lists every state with its n.
 */
export function StateMap({ data, kind, tone = "sequential", description }: StateMapProps) {
  const C = useChartTheme();
  const option = useMemo(() => {
    ensureMap();
    const ramp = tone === "negative" ? C.sequentialNegative : C.sequential;
    const values = data.map((d) => d.value).filter((v): v is number => v !== null);
    const max = values.length ? Math.max(...values) : 1;
    const min = values.length ? Math.min(...values) : 0;
    const byCode = new Map(data.map((d) => [d.code, d]));
    const noData = shapes.features
      .map((f) => f.properties.code)
      .filter((code) => byCode.get(code)?.value == null);
    return {
      tooltip: {
        trigger: "item",
        formatter: (p: { name: string }) => {
          const d = byCode.get(p.name);
          const name = shapes.features.find((f) => f.properties.code === p.name)?.properties.name;
          if (!d || d.value === null)
            return `<strong>${escapeHtml(name ?? p.name)}</strong><br/>No data`;
          const [title, ...rest] = tooltipLines(d);
          return [`<strong>${escapeHtml(title)}</strong>`, ...rest.map(escapeHtml)].join("<br/>");
        },
      },
      visualMap: {
        type: "continuous",
        min: kind === "brl" || kind === "count" ? 0 : min,
        max,
        calculable: false,
        orient: "horizontal",
        left: "center",
        bottom: 0,
        itemWidth: 12,
        itemHeight: 160,
        text: [axisLabel(kind, max), axisLabel(kind, kind === "brl" || kind === "count" ? 0 : min)],
        textStyle: { color: C.axis },
        inRange: { color: ramp },
        seriesIndex: 0,
      },
      series: [
        {
          type: "map",
          map: MAP_NAME,
          nameProperty: "code",
          roam: false,
          top: 8,
          bottom: 40,
          aspectScale: 1,
          selectedMode: false,
          label: { show: false },
          emphasis: {
            label: { show: false },
            itemStyle: { borderColor: C.text, borderWidth: 1.5 },
          },
          itemStyle: { borderColor: C.surface, borderWidth: 1, areaColor: C.surface },
          data: [
            ...data
              .filter((d) => d.value !== null)
              .map((d) => ({
                name: d.code,
                value: d.value,
                itemStyle: d.small ? { decal: hatch(C) } : undefined,
              })),
            ...noData.map((code) => ({
              name: code,
              value: null,
              itemStyle: {
                areaColor: C.surface,
                borderColor: C.grid,
                decal: { ...hatch(C), color: C.grid },
              },
            })),
          ],
        },
      ],
    };
  }, [C, data, kind, tone]);
  return <EChart option={option} description={description} height={380} />;
}
