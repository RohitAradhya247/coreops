import { describe, expect, it } from "vitest";

import type { ApiFailure, FailureKind } from "@/lib/api/failure";

import { loginMessage } from "./actions";

function failure(kind: FailureKind, retryAfterSeconds: number | null = null): ApiFailure {
  return {
    kind,
    status: null,
    code: null,
    message: "",
    requestId: null,
    retryAfterSeconds,
    rows: null,
  };
}

describe("loginMessage", () => {
  it("says the same thing for a wrong password and an unknown email", async () => {
    expect(await loginMessage(failure("unauthorized"))).toBe("Email or password is incorrect.");
  });

  it("turns Retry-After into minutes", async () => {
    expect(await loginMessage(failure("rate_limited", 61))).toBe(
      "Too many failed sign-ins. Try again in 2 minutes.",
    );
    expect(await loginMessage(failure("rate_limited", 30))).toBe(
      "Too many failed sign-ins. Try again in 1 minute.",
    );
  });

  it("explains an unreachable API", async () => {
    expect(await loginMessage(failure("unavailable"))).toMatch(/can't reach the data service/);
  });
});
