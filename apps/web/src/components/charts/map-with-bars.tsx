import { HorizontalBarChart } from "./bar-chart";
import { StateMap, type StateDatum } from "./state-map";

import { byValueDescending } from "@/lib/summaries";

interface MapWithBarsProps {
  data: StateDatum[];
  kind: "brl" | "percent";
  tone: "sequential" | "negative";
  scale: "linear" | "quintile";
  /** "GMV in the last 90 days": used in both descriptions. */
  what: string;
  /** A reference line on the bars, e.g. the overall late rate. */
  reference?: { value: number; label: string };
}

/**
 * The state map and the same values as ranked bars, side by side from xl up: area on a map
 * doesn't show volume, bars do. The map stretches to the bars' height, so the panel has no
 * empty space under it; on narrower screens the map sits above the bars.
 */
export function MapWithBars({ data, kind, tone, scale, what, reference }: MapWithBarsProps) {
  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <StateMap
        data={data}
        kind={kind}
        tone={tone}
        scale={scale}
        fill
        description={`Map of Brazil shading ${data.length} states by ${what}${
          scale === "quintile" ? ", in five classes at the quintiles" : ""
        }; the table lists every value.`}
      />
      <HorizontalBarChart
        data={byValueDescending(data)}
        kind={kind}
        tone={tone === "negative" ? "negative" : "series"}
        reference={reference}
        description={`Bar chart of ${what} for ${data.length} states, largest first.`}
      />
    </div>
  );
}
