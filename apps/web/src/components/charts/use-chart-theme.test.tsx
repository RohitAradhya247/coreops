import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { DARK, LIGHT } from "@/lib/theme/tokens";

import { useChartTheme } from "./use-chart-theme";

afterEach(() => {
  delete document.documentElement.dataset.theme;
});

describe("useChartTheme", () => {
  it("follows data-theme on <html> without a reload", async () => {
    const { result } = renderHook(() => useChartTheme());
    expect(result.current.series).toBe(LIGHT.primary);
    act(() => {
      document.documentElement.dataset.theme = "dark";
    });
    await waitFor(() => expect(result.current.series).toBe(DARK.primary));
    expect(result.current.gap).toBe(DARK.surface);
    act(() => {
      document.documentElement.dataset.theme = "light";
    });
    await waitFor(() => expect(result.current.series).toBe(LIGHT.primary));
  });
});
