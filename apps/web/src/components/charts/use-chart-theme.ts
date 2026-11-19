"use client";

import { useEffect, useMemo, useState } from "react";

import { activeTheme, chartColorsFor, type ChartColors, type ThemeName } from "@/lib/theme/tokens";

/**
 * The chart colours for the theme on screen now. Re-renders when the system theme changes or
 * the theme toggle sets data-theme on <html>, so charts follow a theme change without a reload.
 */
export function useChartTheme(): ChartColors {
  // In the browser, start from the real theme so the first draw is already right (the option is
  // only used in an effect, so this can't cause a hydration mismatch).
  const [theme, setTheme] = useState<ThemeName>(() =>
    typeof window === "undefined" ? "light" : activeTheme(),
  );
  useEffect(() => {
    const update = () => setTheme(activeTheme());
    update();
    const media = window.matchMedia?.("(prefers-color-scheme: dark)");
    media?.addEventListener("change", update);
    const observer = new MutationObserver(update);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });
    return () => {
      media?.removeEventListener("change", update);
      observer.disconnect();
    };
  }, []);
  return useMemo(() => chartColorsFor(theme), [theme]);
}
