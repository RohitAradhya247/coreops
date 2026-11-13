import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import Home from "./page";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Home page", () => {
  it("renders the product name", () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise(() => {})),
    );
    render(<Home />);
    expect(screen.getByRole("heading", { level: 1, name: "CoreOps" })).toBeInTheDocument();
  });

  it("shows API online when /health returns ok", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({ ok: true, json: async () => ({ status: "ok" }) })),
    );
    render(<Home />);
    expect(await screen.findByText("API online")).toBeInTheDocument();
  });

  it("shows API unreachable when the call fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      }),
    );
    render(<Home />);
    expect(await screen.findByText("API unreachable")).toBeInTheDocument();
  });
});
