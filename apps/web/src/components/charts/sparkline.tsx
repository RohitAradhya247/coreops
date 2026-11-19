"use client";

import { useMemo } from "react";

import { EChart, escapeHtml } from "./echart";
import { tooltipLines, type Datum } from "./value-format";
import { useChartTheme } from "./use-chart-theme";

interface SparklineProps {
  data: Datum[];
  description: string;
  tone?: "series" | "negative";
  /** Start at zero (money, counts) or fit the data (rates, scores). */
  fromZero?: boolean;
}

/**
 * A small trend line for an Overview card: no axes, a 2px line, a marker on every point, and
 * small samples and partial months hollow in the caution colour (the same rule as the full
 * line charts). The card's table toggle has every value.
 */
export function Sparkline({
  data,
  description,
  tone = "series",
  fromZero = false,
}: SparklineProps) {
  const C = useChartTheme();
  const option = useMemo(() => {
    const color = tone === "negative" ? C.negative : C.series;
    return {
      grid: { left: 4, right: 6, top: 6, bottom: 6 },
      xAxis: { type: "category", show: false, boundaryGap: false, data: data.map((d) => d.label) },
      yAxis: { type: "value", show: false, scale: !fromZero },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "line", lineStyle: { color: C.axis } },
        formatter: (params: { dataIndex: number }[]) => {
          const [title, ...rest] = tooltipLines(data[params[0].dataIndex]);
          return [`<strong>${escapeHtml(title)}</strong>`, ...rest.map(escapeHtml)].join("<br/>");
        },
      },
      series: [
        {
          type: "line",
          showSymbol: true,
          symbolSize: 4,
          connectNulls: false,
          lineStyle: { width: 2, color },
          itemStyle: { color },
          data: data.map((d) => {
            const hollow = d.small || d.partial !== undefined;
            return {
              value: d.value,
              symbol: hollow ? "emptyCircle" : "circle",
              symbolSize: hollow ? 6 : 4,
              itemStyle: hollow
                ? { color: C.caution, borderColor: C.caution, borderWidth: 2 }
                : undefined,
            };
          }),
        },
      ],
    };
  }, [C, data, tone, fromZero]);
  return <EChart option={option} description={description} height={56} />;
}
