"use client";

import { useMemo } from "react";

import { CHART_COLORS, SEQUENTIAL } from "@/lib/theme/tokens";

import { EChart, escapeHtml } from "./echart";
import { axisLabel, type ValueKind } from "./value-format";

export interface HeatCell {
  x: number;
  y: number;
  value: number;
  display: string;
}

interface HeatmapProps {
  xLabels: string[];
  yLabels: string[];
  cells: HeatCell[];
  kind: ValueKind;
  description: string;
}

/** Magnitude as one hue, light → dark (the sequential ramp from the tokens). */
export function HeatmapChart({ xLabels, yLabels, cells, kind, description }: HeatmapProps) {
  const option = useMemo(() => {
    const max = Math.max(1, ...cells.map((c) => c.value));
    return {
      grid: { left: 8, right: 8, top: 8, bottom: 56, containLabel: true },
      xAxis: {
        type: "category",
        data: xLabels,
        splitArea: { show: false },
        axisTick: { show: false },
        axisLine: { show: false },
        axisLabel: { color: CHART_COLORS.axis, hideOverlap: true },
      },
      yAxis: {
        type: "category",
        data: yLabels,
        // Largest category (index 0) at the top.
        inverse: true,
        axisTick: { show: false },
        axisLine: { show: false },
        axisLabel: { color: CHART_COLORS.text, width: 170, overflow: "truncate" },
      },
      visualMap: {
        // Colour by the value (index 2), not the display string after it.
        dimension: 2,
        min: 0,
        max,
        calculable: false,
        text: [axisLabel(kind, max), axisLabel(kind, 0)],
        orient: "horizontal",
        left: "center",
        bottom: 0,
        itemWidth: 12,
        itemHeight: 160,
        inRange: { color: [...SEQUENTIAL] },
        formatter: (v: number) => axisLabel(kind, v),
        textStyle: { color: CHART_COLORS.axis },
      },
      tooltip: {
        trigger: "item",
        formatter: (p: { data: [number, number, number, string] }) => {
          const [x, y, , display] = p.data;
          return `<strong>${escapeHtml(yLabels[y])}</strong><br/>${escapeHtml(xLabels[x])}: ${escapeHtml(display)}`;
        },
      },
      series: [
        {
          type: "heatmap",
          data: cells.map((c) => [c.x, c.y, c.value, c.display]),
          itemStyle: { borderColor: CHART_COLORS.gap, borderWidth: 2 },
          emphasis: { itemStyle: { borderColor: CHART_COLORS.text, borderWidth: 1 } },
        },
      ],
    };
  }, [xLabels, yLabels, cells, kind]);

  return (
    <EChart
      option={option}
      description={description}
      height={Math.max(220, yLabels.length * 30 + 100)}
    />
  );
}
