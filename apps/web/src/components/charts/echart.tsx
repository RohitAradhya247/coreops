"use client";

import { BarChart, HeatmapChart, LineChart, ScatterChart } from "echarts/charts";
import {
  AriaComponent,
  GridComponent,
  MarkLineComponent,
  TooltipComponent,
  VisualMapComponent,
} from "echarts/components";
import * as echarts from "echarts/core";
import type { EChartsCoreOption } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef } from "react";

import { CHART_COLORS } from "@/lib/theme/tokens";

// Only what the dashboards draw, so the bundle stays small.
echarts.use([
  BarChart,
  LineChart,
  HeatmapChart,
  ScatterChart,
  GridComponent,
  MarkLineComponent,
  TooltipComponent,
  VisualMapComponent,
  AriaComponent,
  SVGRenderer,
]);

/** Text in tooltips is HTML; anything from the data goes through this first. */
export const escapeHtml = (text: string): string => echarts.format.encodeHTML(text);

/** Shared look: recessive axes and grid, token colours, the app's font. */
export const BASE_OPTION = {
  textStyle: { fontFamily: "inherit", color: CHART_COLORS.textSecondary, fontSize: 12 },
  tooltip: {
    backgroundColor: CHART_COLORS.surface,
    borderColor: CHART_COLORS.grid,
    textStyle: { color: CHART_COLORS.text, fontSize: 13 },
    confine: true,
  },
};

function prefersReducedMotion(): boolean {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

interface EChartProps {
  option: EChartsCoreOption;
  /** One sentence describing the chart, for screen readers (the data table has the detail). */
  description: string;
  height: number;
}

/**
 * Renders an ECharts option into an SVG, resizing with its container. The figure is described
 * with role="img" and aria-label; every chart also has a data-table view next to it.
 */
export function EChart({ option, description, height }: EChartProps) {
  const ref = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const chart = echarts.init(element, null, { renderer: "svg" });
    chartRef.current = chart;
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(element);
    return () => {
      observer.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    chartRef.current?.setOption(
      { ...BASE_OPTION, animation: !prefersReducedMotion(), ...option },
      { notMerge: true },
    );
  }, [option]);

  return (
    <div ref={ref} role="img" aria-label={description} className="w-full" style={{ height }} />
  );
}
