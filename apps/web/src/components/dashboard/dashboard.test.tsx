import { render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

import type { ApiFailure, FailureKind } from "@/lib/api/failure";
import type { Scope } from "@/lib/api/types";

import { ChartFrame, clipNote } from "./chart-frame";
import { ChartEmpty, ChartError, ChartSkeleton, IgnoredFilters } from "./states";
import { Stat, StatRow } from "./stat";

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

const scope: Scope = {
  as_of_date: "2018-08-19",
  outcome_maturity_days: 49,
  outcome_mature_through: "2018-07-01",
  window: "core",
  maturity: "mature",
  effective_date_from: "2017-01-01",
  effective_date_to: "2018-07-01",
};

function failure(kind: FailureKind, extra: Partial<ApiFailure> = {}): ApiFailure {
  return {
    kind,
    status: 0,
    code: null,
    message: "",
    requestId: "req-42",
    retryAfterSeconds: null,
    rows: null,
    ...extra,
  };
}

describe("Stat", () => {
  it("shows the value with its n", () => {
    render(
      <StatRow label="Headline">
        <Stat label="Late rate" value="7.07%" nText="n = 83,852 delivered orders" />
      </StatRow>,
    );
    expect(screen.getByLabelText("Headline")).toHaveTextContent("Late rate");
    expect(screen.getByText("7.07%")).toBeInTheDocument();
    expect(screen.getByText("n = 83,852 delivered orders")).toBeInTheDocument();
    expect(screen.queryByText("Small sample")).not.toBeInTheDocument();
  });

  it("marks a small sample and shows No data rather than 0", () => {
    render(
      <StatRow label="Headline">
        <Stat label="Late rate" value="No data" nText="n = 0 delivered orders" small />
      </StatRow>,
    );
    expect(screen.getByText("No data")).toBeInTheDocument();
    expect(screen.getByText("Small sample")).toBeInTheDocument();
  });
});

describe("ChartError", () => {
  const links = { resetHref: "/sales", retryHref: "/sales?x=1" };

  it("offers narrower ranges for too_many_rows, with the row count", () => {
    render(
      <ChartError
        failure={failure("too_many_rows", { rows: 1245 })}
        narrow={[{ label: "2017", href: "/sales?from=2017-01-01&to=2017-12-31" }]}
        {...links}
      />,
    );
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("API: 1,245 rows, limit 1,000");
    expect(within(alert).getByRole("link", { name: "2017" })).toHaveAttribute(
      "href",
      "/sales?from=2017-01-01&to=2017-12-31",
    );
    expect(alert).toHaveTextContent("req-42");
  });

  it.each([
    ["forbidden", "Your role can't see this chart."],
    ["validation", "The filters couldn't be applied."],
    ["marts_unavailable", "The data hasn't been loaded yet."],
    ["unavailable", "CoreOps can't reach the data service."],
    ["unknown", "CoreOps can't reach the data service."],
  ] as const)("%s → %s", (kind, text) => {
    render(<ChartError failure={failure(kind)} {...links} />);
    expect(screen.getByRole("alert")).toHaveTextContent(text);
  });

  it("links to reset on a validation error and retry when unavailable", () => {
    const { unmount } = render(<ChartError failure={failure("validation")} {...links} />);
    expect(screen.getByRole("link", { name: "Reset filters" })).toHaveAttribute("href", "/sales");
    unmount();
    render(<ChartError failure={failure("unavailable")} {...links} />);
    expect(screen.getByRole("link", { name: "Try again" })).toHaveAttribute("href", "/sales?x=1");
  });
});

describe("empty, loading and ignored filters", () => {
  it("explains an empty result", () => {
    render(<ChartEmpty filters={["Customer state: Acre (AC)"]} clearHref="/delivery" />);
    expect(screen.getByRole("status")).toHaveTextContent("No orders match these filters.");
    expect(screen.getByRole("link")).toHaveAttribute("href", "/delivery");
  });

  it("is busy while loading", () => {
    const { container } = render(<ChartSkeleton label="GMV over time" height={200} />);
    expect(container.firstChild).toHaveAttribute("aria-busy", "true");
    expect(screen.getByText("Loading GMV over time…")).toBeInTheDocument();
  });

  it("lists ignored URL values, and nothing when there are none", () => {
    const { container, rerender } = render(<IgnoredFilters ignored={[]} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<IgnoredFilters ignored={["state=XX"]} />);
    expect(screen.getByRole("status")).toHaveTextContent("Ignored an invalid filter: state=XX");
  });
});

describe("ChartFrame", () => {
  it("shows filters, notes, a table toggle and the source", () => {
    render(
      <ChartFrame
        chartId="delivery-late-by-month"
        title="Late rate by month"
        requests={["GET /v1/deliveries/summary?group_by=month"]}
        scope={scope}
        filtersApplied={["Orders placed 1 Jan 2017 to 19 Aug 2018"]}
        notes={["Counted to 1 Jul 2018"]}
        table={{ columns: [{ key: "m", label: "Month" }], rows: [{ m: "Jan 2017" }] }}
      >
        <div>chart</div>
      </ChartFrame>,
    );
    const section = screen.getByRole("region", { name: "Late rate by month" });
    expect(section).toHaveTextContent("Filters applied: Orders placed 1 Jan 2017 to 19 Aug 2018");
    expect(section).toHaveTextContent("Counted to 1 Jul 2018");
    expect(screen.getByText("Show the numbers as a table")).toBeInTheDocument();
    expect(screen.getByText("GET /v1/deliveries/summary?group_by=month")).toBeInTheDocument();
    expect(screen.getByText("marts.fct_deliveries")).toBeInTheDocument();
    expect(section).toHaveTextContent("counted 1 Jan 2017 to 1 Jul 2018");
  });
});

describe("clipNote", () => {
  it("explains a clipped range and stays quiet otherwise", () => {
    expect(clipNote(scope, "2018-08-19")).toBe(
      "Counted to 1 Jul 2018: later orders haven't had 49 days to be delivered and reviewed.",
    );
    expect(clipNote(scope, "2018-06-30")).toBeNull();
    expect(clipNote(null, "2018-08-19")).toBeNull();
    // The whole range is after the cut-off: say nothing is mature, not "counted to".
    expect(clipNote({ ...scope, effective_date_from: "2018-07-02" }, "2018-08-19")).toBe(
      "No order in this range is mature yet: delivery and review figures count orders placed up to 1 Jul 2018 (49-day maturity).",
    );
  });
});
