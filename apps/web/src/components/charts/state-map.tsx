"use client";

import * as echarts from "echarts/core";
import { useMemo } from "react";

import { classOf, quantileClasses, type ColourClass } from "@/lib/classes";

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
  /**
   * "quintile": five classes at the quintiles of the state values, so states other than a
   * dominant one can be told apart (GMV). "linear": a continuous scale (late rate).
   */
  scale?: "linear" | "quintile";
  description: string;
  /** Take the height of the grid cell (beside the ranked bars), at least 380 px. */
  fill?: boolean;
}

/** The quintile legend: one swatch and its class edges per class, in HTML so it wraps. */
function ClassLegend({
  classes,
  ramp,
  kind,
}: {
  classes: ColourClass[];
  ramp: string[];
  kind: ValueKind;
}) {
  return (
    <ul
      aria-label="Colour classes (quintiles of the state values)"
      className="flex flex-wrap justify-center gap-x-4 gap-y-1 text-xs text-ink-secondary"
    >
      {classes.map((c) => (
        <li key={`${c.min}-${c.max}`} className="flex items-center gap-1.5">
          {/* The swatch colour is a token value from useChartTheme, set as a style. */}
          <span
            aria-hidden
            className="inline-block size-3 rounded-[2px]"
            style={{ background: ramp[c.step] }}
          />
          {axisLabel(kind, c.min)} to {axisLabel(kind, c.max)}
        </li>
      ))}
    </ul>
  );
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
export function StateMap({
  data,
  kind,
  tone = "sequential",
  scale = "linear",
  description,
  fill = false,
}: StateMapProps) {
  const C = useChartTheme();
  const ramp = tone === "negative" ? C.sequentialNegative : C.sequential;
  const classes = useMemo(
    () =>
      scale === "quintile"
        ? quantileClasses(
            data.map((d) => d.value).filter((v): v is number => v !== null),
            5,
            ramp.length,
          )
        : [],
    [data, scale, ramp.length],
  );
  const option = useMemo(() => {
    ensureMap();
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
      // Linear: a continuous ECharts scale. Quintile: each state's class colour is set on the
      // state itself and the legend is HTML (ClassLegend), so there is no visualMap.
      visualMap:
        scale === "quintile"
          ? undefined
          : {
              type: "continuous",
              min: kind === "brl" || kind === "count" ? 0 : min,
              max,
              calculable: false,
              orient: "horizontal",
              left: "center",
              bottom: 0,
              itemWidth: 12,
              itemHeight: 160,
              text: [
                axisLabel(kind, max),
                axisLabel(kind, kind === "brl" || kind === "count" ? 0 : min),
              ],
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
          // All four bounds: the map keeps its shape and fits inside the cell, whichever of
          // width or height is the limit (with only top and bottom it overflowed sideways).
          top: 8,
          bottom: scale === "quintile" ? 8 : 40,
          left: 8,
          right: 8,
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
                itemStyle: {
                  ...(scale === "quintile" && d.value !== null
                    ? { areaColor: ramp[classOf(classes, d.value)?.step ?? 0] }
                    : {}),
                  ...(d.small ? { decal: hatch(C) } : {}),
                },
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
  }, [C, data, kind, ramp, scale, classes]);
  const chart = (
    <EChart
      option={option}
      description={description}
      height={fill ? "fill" : 380}
      minHeight={380}
    />
  );
  if (scale !== "quintile") return fill ? <div className="h-full">{chart}</div> : chart;
  return (
    <div className={`flex flex-col gap-2 ${fill ? "h-full" : ""}`}>
      <div className={fill ? "min-h-0 flex-1" : ""}>{chart}</div>
      <ClassLegend classes={classes} ramp={ramp} kind={kind} />
    </div>
  );
}
