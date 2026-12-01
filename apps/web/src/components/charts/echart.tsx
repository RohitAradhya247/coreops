"use client";

import { BarChart, HeatmapChart, LineChart, MapChart, ScatterChart } from "echarts/charts";
import {
  AriaComponent,
  GeoComponent,
  GridComponent,
  MarkLineComponent,
  TooltipComponent,
  VisualMapComponent,
} from "echarts/components";
import * as echarts from "echarts/core";
import type { EChartsCoreOption } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef } from "react";

import type { ChartColors } from "@/lib/theme/tokens";

import { useChartTheme } from "./use-chart-theme";

// Only what the dashboards draw, so the bundle stays small.
echarts.use([
  BarChart,
  LineChart,
  MapChart,
  HeatmapChart,
  ScatterChart,
  GeoComponent,
  GridComponent,
  MarkLineComponent,
  TooltipComponent,
  VisualMapComponent,
  AriaComponent,
  SVGRenderer,
]);

/** Text in tooltips is HTML; anything from the data goes through this first. */
export const escapeHtml = (text: string): string => echarts.format.encodeHTML(text);

/** Shared look: recessive axes and grid, token colours, the page's real font. */
export function baseOption(C: ChartColors, fontFamily: string) {
  return {
    textStyle: { fontFamily, color: C.textSecondary, fontSize: 12 },
    tooltip: {
      backgroundColor: C.surface,
      borderColor: C.grid,
      textStyle: { color: C.text, fontSize: 13 },
      confine: true,
    },
  };
}

function prefersReducedMotion(): boolean {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

/** Resolves once the self-hosted font has loaded, so labels are measured in the face they're drawn in. */
function fontsReady(): Promise<unknown> {
  return document.fonts?.ready ?? Promise.resolve();
}

interface EChartProps {
  option: EChartsCoreOption;
  /** One sentence describing the chart, for screen readers (the data table has the detail). */
  description: string;
  /** Pixels, or "fill" to take the height of its container (at least `minHeight`). */
  height: number | "fill";
  minHeight?: number;
}

/**
 * Renders an ECharts option into an SVG, resizing with its container. The figure is described
 * with role="img" and aria-label; every chart also has a data-table view next to it.
 *
 * data-chart-ready is "true" only after ECharts reports it has finished drawing the current
 * option (its "finished" event), and goes back to "false" while a new option (a theme change, a
 * resize) is drawn. The e2e helper chartsSettled() waits for it and for drawn marks, so a
 * screenshot can't catch a blank or half-drawn chart.
 */
export function EChart({ option, description, height, minHeight = 0 }: EChartProps) {
  const ref = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const C = useChartTheme();

  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const chart = echarts.init(element, null, { renderer: "svg" });
    chartRef.current = chart;
    chart.on("finished", () => element.setAttribute("data-chart-ready", "true"));
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(element);
    return () => {
      observer.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    let live = true;
    const element = ref.current;
    element?.setAttribute("data-chart-ready", "false");
    void fontsReady().then(() => {
      const chart = chartRef.current;
      if (!live || !chart || !element) return;
      const font = getComputedStyle(element).fontFamily;
      chart.setOption(
        { ...baseOption(C, font), animation: !prefersReducedMotion(), ...option },
        { notMerge: true },
      );
    });
    return () => {
      live = false;
    };
  }, [C, option]);

  return (
    <div
      ref={ref}
      role="img"
      aria-label={description}
      data-echart=""
      data-chart-ready="false"
      className="w-full"
      style={height === "fill" ? { height: "100%", minHeight } : { height }}
    />
  );
}
