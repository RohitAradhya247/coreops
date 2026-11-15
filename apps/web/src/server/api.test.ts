import { afterEach, describe, expect, it, vi } from "vitest";

import { createApiClient, settle } from "./api";

function jsonResponse(status: number, payload: unknown, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "content-type": "application/json", ...headers },
  });
}

describe("createApiClient", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("sends the bearer token, the client address and typed query parameters", async () => {
    const seen: Request[] = [];
    const client = createApiClient({
      token: "tok",
      clientAddress: "203.0.113.5",
      baseUrl: "http://api.test",
      fetchImpl: async (input) => {
        seen.push(input as Request);
        return jsonResponse(200, { data: [], scope: {} });
      },
    });
    const result = await settle(
      client.GET("/v1/sales/daily", {
        params: { query: { grain: "month", date_from: "2017-01-01" } },
      }),
      "sales_daily",
    );
    expect(result.ok).toBe(true);
    const request = seen[0];
    expect(request.url).toBe("http://api.test/v1/sales/daily?grain=month&date_from=2017-01-01");
    expect(request.headers.get("authorization")).toBe("Bearer tok");
    expect(request.headers.get("x-forwarded-for")).toBe("203.0.113.5");
    expect(request.cache).toBe("no-store");
  });

  it("sends no Authorization or X-Forwarded-For when there is none", async () => {
    let request: Request | undefined;
    const client = createApiClient({
      baseUrl: "http://api.test",
      fetchImpl: async (input) => {
        request = input as Request;
        return jsonResponse(200, { status: "ok" });
      },
    });
    await settle(client.GET("/health"), "health");
    expect(request?.headers.has("authorization")).toBe(false);
    expect(request?.headers.has("x-forwarded-for")).toBe(false);
  });

  it("maps an error response to an ApiFailure", async () => {
    vi.spyOn(process.stdout, "write").mockImplementation(() => true);
    const client = createApiClient({
      baseUrl: "http://api.test",
      fetchImpl: async () =>
        jsonResponse(503, {
          error: { code: "marts_unavailable", message: "no marts", request_id: "r1" },
        }),
    });
    const result = await settle(client.GET("/v1/meta/as-of"), "meta");
    expect(result).toEqual({
      ok: false,
      failure: expect.objectContaining({ kind: "marts_unavailable", requestId: "r1", status: 503 }),
    });
  });

  it("maps a network error to unavailable", async () => {
    vi.spyOn(process.stdout, "write").mockImplementation(() => true);
    const client = createApiClient({
      baseUrl: "http://api.test",
      fetchImpl: async () => {
        throw new TypeError("fetch failed");
      },
    });
    const result = await settle(client.GET("/v1/meta/as-of"), "meta");
    expect(result).toMatchObject({
      ok: false,
      failure: { kind: "unavailable", code: "network_error" },
    });
  });
});
