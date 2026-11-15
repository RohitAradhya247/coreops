import { describe, expect, it } from "vitest";

import { failureFromException, failureFromResponse, rowsFromMessage } from "./failure";

const headers = (values: Record<string, string> = {}) => new Headers(values);
const body = (code: string, message = "msg", request_id = "req-1") => ({
  error: { code, message, request_id },
});

describe("failureFromResponse", () => {
  it.each([
    [401, "invalid_token", "unauthorized"],
    [403, "forbidden", "forbidden"],
    [404, "not_found", "not_found"],
    [422, "validation_error", "validation"],
    [429, "rate_limited", "rate_limited"],
    [503, "marts_unavailable", "marts_unavailable"],
    [503, "database_unavailable", "unavailable"],
    [500, "internal_error", "unavailable"],
    [418, "teapot", "unknown"],
  ])("%i %s → %s", (status, code, kind) => {
    expect(failureFromResponse(status, body(code), headers()).kind).toBe(kind);
  });

  it("reads too_many_rows with the row count", () => {
    const failure = failureFromResponse(
      422,
      body(
        "too_many_rows",
        "This query returns 1,245 rows; the limit is 1,000. Narrow it with date_from/date_to, a category or a state.",
      ),
      headers(),
    );
    expect(failure).toMatchObject({ kind: "too_many_rows", rows: 1245, code: "too_many_rows" });
  });

  it("keeps the request id, falling back to the header", () => {
    expect(failureFromResponse(403, body("forbidden"), headers()).requestId).toBe("req-1");
    expect(failureFromResponse(500, "oops", headers({ "x-request-id": "hdr" })).requestId).toBe(
      "hdr",
    );
  });

  it("reads Retry-After seconds and ignores dates", () => {
    expect(
      failureFromResponse(429, body("rate_limited"), headers({ "retry-after": "120" }))
        .retryAfterSeconds,
    ).toBe(120);
    expect(
      failureFromResponse(429, body("rate_limited"), headers({ "retry-after": "Wed, 21 Oct 2015" }))
        .retryAfterSeconds,
    ).toBeNull();
  });

  it("copes with a body that isn't the error shape", () => {
    const failure = failureFromResponse(502, "<html>", headers());
    expect(failure).toMatchObject({
      kind: "unavailable",
      code: null,
      message: "The API answered 502.",
    });
  });
});

describe("failureFromException", () => {
  it("tells a timeout from a network error", () => {
    expect(failureFromException(new DOMException("t", "TimeoutError")).code).toBe("timeout");
    expect(failureFromException(new TypeError("fetch failed")).code).toBe("network_error");
    expect(failureFromException(new TypeError("x")).kind).toBe("unavailable");
  });
});

describe("rowsFromMessage", () => {
  it("parses or returns null", () => {
    expect(rowsFromMessage("This query returns 2,000 rows; the limit")).toBe(2000);
    expect(rowsFromMessage("something else")).toBeNull();
    expect(rowsFromMessage(null)).toBeNull();
  });
});
