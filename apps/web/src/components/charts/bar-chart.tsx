"use client";

import { useMemo } from "react";

import { useChartTheme } from "./use-chart-theme";
import type { ChartColors } from "@/lib/theme/tokens";

import { EChart, escapeHtml } from "./echart";
import { formatCount } from "@/lib/format/numbers";

import { axisLabel, barLabel, tooltipLines, type Datum, type ValueKind } from "./value-format";

interface BarChartProps {
  data: Datum[];
  kind: ValueKind;
  description: string;
  /** "negative" for measures where bigger is worse (late rate). */
  tone?: "series" | "negative";
  /** Optional reference line, e.g. the overall late rate. */
  reference?: { value: number; label: string };
}

/** Hatching for small samples, in the current theme's surface colour. */
const smallDecal = (C: ChartColors) => ({
  symbol: "rect",
  dashArrayX: [1, 0],
  dashArrayY: [3, 3],
  rotation: Math.PI / 4,
  color: C.surface,
});

/** Horizontal bars, largest first as given; labels on the left so long names stay readable. */
export function HorizontalBarChart({
  data,
  kind,
  description,
  tone = "series",
  reference,
}: BarChartProps) {
  const C = useChartTheme();
  const option = useMemo(() => {
    const color = tone === "negative" ? C.negative : C.series;
    const rows = [...data].reverse(); // ECharts draws category axes bottom-up
    return {
      grid: {
        left: 8,
        right: data.some((d) => d.nCount !== undefined) ? 150 : 110,
        top: reference ? 28 : 8,
        bottom: 24,
        containLabel: true,
      },
      xAxis: {
        type: "value",
        splitNumber: 4,
        axisLabel: {
          formatter: (v: number) => axisLabel(kind, v),
          color: C.axis,
          hideOverlap: true,
        },
        splitLine: { lineStyle: { color: C.grid } },
      },
      yAxis: {
        type: "category",
        data: rows.map((d) => d.label),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: C.grid } },
        axisLabel: { color: C.text, width: 170, overflow: "truncate" },
      },
      tooltip: {
        trigger: "item",
        formatter: (p: { dataIndex: number }) => {
          const [title, ...rest] = tooltipLines(rows[p.dataIndex]);
          return [`<strong>${escapeHtml(title)}</strong>`, ...rest.map(escapeHtml)].join("<br/>");
        },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 18,
          // Value and n beside every bar, so a 0% bar on a small sample still reads as one.
          label: {
            show: true,
            position: "right",
            color: C.textSecondary,
            fontSize: 11,
            formatter: (p: { dataIndex: number }) => barLabel(rows[p.dataIndex], formatCount),
          },
          data: rows.map((d) => ({
            value: d.value,
            itemStyle: {
              color: d.small ? C.caution : color,
              borderRadius: [0, 4, 4, 0],
              decal: d.small ? smallDecal(C) : undefined,
            },
          })),
          markLine: reference
            ? {
                symbol: "none",
                silent: true,
                lineStyle: { color: C.text, type: "dashed", width: 1 },
                label: {
                  formatter: reference.label,
                  color: C.text,
                  position: "end",
                  distance: 6,
                },
                data: [{ xAxis: reference.value }],
              }
            : undefined,
        },
      ],
    };
  }, [C, data, kind, tone, reference]);

  return (
    <EChart
      option={option}
      description={description}
      height={Math.max(160, data.length * 26 + 48)}
    />
  );
}

/** Vertical bars for a short ordered scale (review scores 1–5). */
export function ColumnChart({ data, kind, description }: BarChartProps) {
  const C = useChartTheme();
  const option = useMemo(
    () => ({
      grid: { left: 8, right: 8, top: 24, bottom: 8, containLabel: true },
      xAxis: {
        type: "category",
        data: data.map((d) => d.label),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: C.grid } },
        axisLabel: { color: C.text },
      },
      yAxis: {
        type: "value",
        axisLabel: { formatter: (v: number) => axisLabel(kind, v), color: C.axis },
        splitLine: { lineStyle: { color: C.grid } },
      },
      tooltip: {
        trigger: "item",
        formatter: (p: { dataIndex: number }) => {
          const d = data[p.dataIndex];
          return [
            `<strong>${escapeHtml(d.label)}</strong>`,
            escapeHtml(d.display),
            escapeHtml(d.nText ?? ""),
          ]
            .filter(Boolean)
            .join("<br/>");
        },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 56,
          label: {
            show: true,
            position: "top",
            color: C.text,
            formatter: (p: { dataIndex: number }) => data[p.dataIndex].display,
          },
          data: data.map((d) => ({
            value: d.value,
            itemStyle: { color: C.series, borderRadius: [4, 4, 0, 0] },
          })),
        },
      ],
    }),
    [C, data, kind],
  );
  return <EChart option={option} description={description} height={260} />;
}
