"use client";

import { useMemo } from "react";

import { CHART_COLORS } from "@/lib/theme/tokens";

import { EChart, escapeHtml } from "./echart";
import { axisLabel, tooltipLines, type Datum, type ValueKind } from "./value-format";

interface LineChartProps {
  data: Datum[];
  kind: ValueKind;
  description: string;
  tone?: "series" | "negative";
  /** Start the value axis at zero (money, counts) or fit the data (scores). */
  fromZero?: boolean;
}

/** One series over time: 2px line, a marker on every point; small samples and partial periods hollow ochre. */
export function TimeSeriesChart({
  data,
  kind,
  description,
  tone = "series",
  fromZero = true,
}: LineChartProps) {
  const option = useMemo(() => {
    const color = tone === "negative" ? CHART_COLORS.negative : CHART_COLORS.series;
    return {
      grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
      xAxis: {
        type: "category",
        data: data.map((d) => d.label),
        boundaryGap: false,
        axisTick: { show: false },
        axisLine: { lineStyle: { color: CHART_COLORS.grid } },
        axisLabel: { color: CHART_COLORS.axis, hideOverlap: true },
      },
      yAxis: {
        type: "value",
        scale: !fromZero,
        axisLabel: { formatter: (v: number) => axisLabel(kind, v), color: CHART_COLORS.axis },
        splitLine: { lineStyle: { color: CHART_COLORS.grid } },
      },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "line", lineStyle: { color: CHART_COLORS.axis } },
        formatter: (params: { dataIndex: number }[]) => {
          const [title, ...rest] = tooltipLines(data[params[0].dataIndex]);
          return [`<strong>${escapeHtml(title)}</strong>`, ...rest.map(escapeHtml)].join("<br/>");
        },
      },
      series: [
        {
          type: "line",
          // Markers on every point, smaller when points are dense (daily).
          showSymbol: true,
          symbolSize: data.length > 60 ? 4 : 8,
          connectNulls: false,
          lineStyle: { width: 2, color },
          itemStyle: { color },
          data: data.map((d) => {
            const hollow = d.small || d.partial !== undefined;
            return {
              value: d.value,
              symbol: hollow ? "emptyCircle" : "circle",
              itemStyle: hollow
                ? { color: CHART_COLORS.caution, borderColor: CHART_COLORS.caution, borderWidth: 2 }
                : undefined,
            };
          }),
        },
      ],
    };
  }, [data, kind, tone, fromZero]);

  return <EChart option={option} description={description} height={280} />;
}
