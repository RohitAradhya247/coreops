"use client";

import { useMemo } from "react";

import { CHART_COLORS } from "@/lib/theme/tokens";

import { EChart, escapeHtml } from "./echart";
import { axisLabel, type ValueKind } from "./value-format";

export interface ScatterPoint {
  x: number;
  y: number;
  /** Dot area follows this (e.g. GMV). */
  size: number;
  /** Tooltip lines, already formatted. */
  lines: string[];
}

interface ScatterProps {
  points: ScatterPoint[];
  xKind: ValueKind;
  yKind: ValueKind;
  xName: string;
  yName: string;
  description: string;
}

/** One series of dots with a 2px surface ring so overlapping dots stay distinct. */
export function ScatterChart({ points, xKind, yKind, xName, yName, description }: ScatterProps) {
  const option = useMemo(() => {
    const maxSize = Math.max(1, ...points.map((p) => p.size));
    return {
      grid: { left: 16, right: 24, top: 24, bottom: 40, containLabel: true },
      xAxis: {
        type: "value",
        name: xName,
        nameLocation: "middle",
        nameGap: 32,
        nameTextStyle: { color: CHART_COLORS.text },
        axisLabel: { formatter: (v: number) => axisLabel(xKind, v), color: CHART_COLORS.axis },
        splitLine: { lineStyle: { color: CHART_COLORS.grid } },
      },
      yAxis: {
        type: "value",
        name: yName,
        nameTextStyle: { color: CHART_COLORS.text, align: "left" },
        scale: true,
        axisLabel: { formatter: (v: number) => axisLabel(yKind, v), color: CHART_COLORS.axis },
        splitLine: { lineStyle: { color: CHART_COLORS.grid } },
      },
      tooltip: {
        trigger: "item",
        formatter: (p: { dataIndex: number }) =>
          points[p.dataIndex].lines.map(escapeHtml).join("<br/>"),
      },
      series: [
        {
          type: "scatter",
          data: points.map((p) => [p.x, p.y]),
          // Area, not radius, follows the value: radius ∝ √value, 8px to 28px across.
          symbolSize: (_: unknown, p: { dataIndex: number }) =>
            8 + 20 * Math.sqrt(points[p.dataIndex].size / maxSize),
          itemStyle: {
            color: CHART_COLORS.series,
            opacity: 0.75,
            borderColor: CHART_COLORS.gap,
            borderWidth: 2,
          },
        },
      ],
    };
  }, [points, xKind, yKind, xName, yName]);

  return <EChart option={option} description={description} height={380} />;
}
