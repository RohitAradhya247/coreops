import { describe, expect, it } from "vitest";

import { STATIC_SECURITY_HEADERS, buildCsp, makeNonce } from "./headers";

function directives(csp: string): Map<string, string> {
  return new Map(
    csp.split("; ").map((part) => {
      const [name, ...values] = part.split(" ");
      return [name, values.join(" ")];
    }),
  );
}

describe("buildCsp", () => {
  it("production: nonce scripts and styles, nothing inline but style attributes", () => {
    const csp = directives(buildCsp({ nonce: "abc", dev: false }));
    expect(csp.get("default-src")).toBe("'self'");
    expect(csp.get("script-src")).toBe("'self' 'nonce-abc' 'strict-dynamic'");
    expect(csp.get("style-src-elem")).toBe("'self' 'nonce-abc'");
    expect(csp.get("style-src-attr")).toBe("'unsafe-inline'");
    expect(csp.get("connect-src")).toBe("'self'");
    expect(csp.get("frame-ancestors")).toBe("'none'");
    expect(csp.get("form-action")).toBe("'self'");
    expect(csp.get("base-uri")).toBe("'none'");
    expect(csp.get("object-src")).toBe("'none'");
    expect(buildCsp({ nonce: "abc", dev: false })).not.toContain("unsafe-eval");
  });

  it("development adds eval, the HMR websocket and inline <style> only", () => {
    const csp = directives(buildCsp({ nonce: "abc", dev: true }));
    expect(csp.get("script-src")).toContain("'unsafe-eval'");
    expect(csp.get("connect-src")).toBe("'self' ws: wss:");
    expect(csp.get("style-src-elem")).toBe("'self' 'unsafe-inline'");
  });
});

describe("makeNonce", () => {
  it("is base64 of 16 random bytes and differs each time", () => {
    const a = makeNonce();
    expect(a).toMatch(/^[A-Za-z0-9+/]{22}==$/);
    expect(makeNonce()).not.toBe(a);
  });
});

describe("static headers", () => {
  it("include the planned set", () => {
    expect(Object.fromEntries(STATIC_SECURITY_HEADERS.map((h) => [h.key, h.value]))).toMatchObject({
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "same-origin",
      "X-Frame-Options": "DENY",
      "Cross-Origin-Opener-Policy": "same-origin",
      "Cross-Origin-Resource-Policy": "same-origin",
    });
  });
});
