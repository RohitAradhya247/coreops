import { describe, expect, it, vi } from "vitest";

import { fetchApiHealth } from "./api";

function fakeFetch(response: Partial<Response> | Error): typeof fetch {
  return vi.fn(async () => {
    if (response instanceof Error) throw response;
    return response as Response;
  }) as unknown as typeof fetch;
}

describe("fetchApiHealth", () => {
  it("returns ok when /health answers 200 with status ok", async () => {
    const fetchImpl = fakeFetch({ ok: true, json: async () => ({ status: "ok" }) });
    await expect(fetchApiHealth("http://api.test", fetchImpl)).resolves.toBe("ok");
    expect(fetchImpl).toHaveBeenCalledWith("http://api.test/health", { cache: "no-store" });
  });

  it("returns down on a non-2xx response", async () => {
    const fetchImpl = fakeFetch({ ok: false, json: async () => ({ status: "ok" }) });
    await expect(fetchApiHealth("http://api.test", fetchImpl)).resolves.toBe("down");
  });

  it("returns down on an unexpected body", async () => {
    const fetchImpl = fakeFetch({ ok: true, json: async () => ({ nope: true }) });
    await expect(fetchApiHealth("http://api.test", fetchImpl)).resolves.toBe("down");
  });

  it("returns down when the network call throws", async () => {
    const fetchImpl = fakeFetch(new TypeError("Failed to fetch"));
    await expect(fetchApiHealth("http://api.test", fetchImpl)).resolves.toBe("down");
  });
});
