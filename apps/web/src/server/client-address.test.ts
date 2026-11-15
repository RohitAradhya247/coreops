import type { IncomingMessage } from "node:http";

import { describe, expect, it } from "vitest";

import {
  CLIENT_ADDRESS_HEADERS,
  normaliseAddress,
  parseTrustedProxies,
  resolveClientAddress,
  sanitiseClientAddress,
} from "./client-address.mjs";

const PROXY = "10.0.0.5";
const trusted = parseTrustedProxies(`${PROXY}, 10.0.0.6`);
const none = parseTrustedProxies("");

function fakeRequest(peer: string, headers: Record<string, string>): IncomingMessage {
  const rawHeaders = Object.entries(headers).flat();
  const lower = Object.fromEntries(Object.entries(headers).map(([k, v]) => [k.toLowerCase(), v]));
  return {
    socket: { remoteAddress: peer },
    headers: lower,
    rawHeaders,
  } as unknown as IncomingMessage;
}

describe("resolveClientAddress", () => {
  it("uses the socket peer when there is no X-Forwarded-For", () => {
    expect(resolveClientAddress("203.0.113.5", undefined, none)).toBe("203.0.113.5");
  });

  it("ignores a forged X-Forwarded-For from an untrusted peer", () => {
    expect(resolveClientAddress("203.0.113.5", "1.2.3.4", none)).toBe("203.0.113.5");
    expect(resolveClientAddress("203.0.113.5", "1.2.3.4, 5.6.7.8", trusted)).toBe("203.0.113.5");
  });

  it("walks a trusted proxy chain from the right to the nearest untrusted hop", () => {
    // forged-by-client, real client, second trusted proxy; peer is the first trusted proxy
    expect(resolveClientAddress(PROXY, "9.9.9.9, 198.51.100.7, 10.0.0.6", trusted)).toBe(
      "198.51.100.7",
    );
    expect(resolveClientAddress(PROXY, ["9.9.9.9", "198.51.100.7"], trusted)).toBe("198.51.100.7");
  });

  it("treats a proxy that isn't on the list as the client", () => {
    expect(resolveClientAddress("10.0.0.99", "198.51.100.7", trusted)).toBe("10.0.0.99");
  });

  it("stops at garbage in a trusted chain and uses the last good hop", () => {
    expect(resolveClientAddress(PROXY, "198.51.100.7, not-an-ip, 10.0.0.6", trusted)).toBe(
      "10.0.0.6",
    );
    expect(resolveClientAddress(PROXY, "unknown", trusted)).toBe(PROXY);
  });

  it("falls back to the leftmost hop when every hop is trusted", () => {
    expect(resolveClientAddress(PROXY, "10.0.0.6", trusted)).toBe("10.0.0.6");
    expect(resolveClientAddress(PROXY, undefined, trusted)).toBe(PROXY);
  });

  it("handles IPv6 peers and chains", () => {
    expect(resolveClientAddress("2001:DB8::1", "1.2.3.4", none)).toBe("2001:db8::1");
    const v6trusted = parseTrustedProxies("fd00::5");
    expect(resolveClientAddress("fd00::5", "[2001:db8::7]:4711", v6trusted)).toBe("2001:db8::7");
  });

  it("handles IPv4-mapped IPv6 peers (how Node reports IPv4 on a dual-stack socket)", () => {
    expect(resolveClientAddress("::ffff:203.0.113.5", undefined, none)).toBe("203.0.113.5");
    expect(resolveClientAddress("::ffff:10.0.0.5", "198.51.100.7", trusted)).toBe("198.51.100.7");
  });

  it("trusts loopback (Next calling back into its own server), never a remote peer", () => {
    expect(resolveClientAddress("127.0.0.1", "192.168.65.1", none)).toBe("192.168.65.1");
    expect(resolveClientAddress("::ffff:127.0.0.1", "192.168.65.1", none)).toBe("192.168.65.1");
    expect(resolveClientAddress("::1", undefined, none)).toBe("::1");
    expect(resolveClientAddress("192.168.65.1", "127.0.0.1", none)).toBe("192.168.65.1");
  });

  it("returns null when the peer isn't an IP address", () => {
    expect(resolveClientAddress(undefined, "1.2.3.4", none)).toBeNull();
  });
});

describe("normaliseAddress", () => {
  it.each([
    ["203.0.113.5", "203.0.113.5"],
    [" 203.0.113.5:8080 ", "203.0.113.5"],
    ["[::1]", "::1"],
    ["[2001:db8::1]:443", "2001:db8::1"],
    ["fe80::1%eth0", "fe80::1"],
    ["::ffff:203.0.113.5", "203.0.113.5"],
    ["::ffff:cb00:7105", "203.0.113.5"],
    ["2001:DB8::1", "2001:db8::1"],
    ["999.1.1.1", null],
    ["example.com", null],
    ["", null],
    [undefined, null],
  ])("%s → %s", (input, expected) => {
    expect(normaliseAddress(input)).toBe(expected);
  });
});

describe("parseTrustedProxies", () => {
  it("parses a list and refuses a typo", () => {
    expect([...parseTrustedProxies(" 10.0.0.5 ,::ffff:10.0.0.6,")]).toEqual([
      "127.0.0.1",
      "::1",
      "10.0.0.5",
      "10.0.0.6",
    ]);
    expect(() => parseTrustedProxies("10.0.0.5, ingress.azure")).toThrow(/not an IP address/);
  });
});

describe("sanitiseClientAddress", () => {
  it("removes every client-address header and sets exactly one X-Forwarded-For", () => {
    const forged = Object.fromEntries(CLIENT_ADDRESS_HEADERS.map((h) => [h, "6.6.6.6"]));
    const req = fakeRequest("203.0.113.5", {
      Host: "web",
      "X-Forwarded-For": "1.2.3.4, 5.6.7.8",
      ...forged,
    });
    expect(sanitiseClientAddress(req, none)).toBe("203.0.113.5");
    for (const name of CLIENT_ADDRESS_HEADERS.filter((h) => h !== "x-forwarded-for")) {
      expect(req.headers[name]).toBeUndefined();
    }
    expect(req.headers["x-forwarded-for"]).toBe("203.0.113.5");
    expect(req.rawHeaders).toEqual(["Host", "web", "X-Forwarded-For", "203.0.113.5"]);
  });

  it("keeps the client from a trusted proxy, as one address", () => {
    const req = fakeRequest(PROXY, { "X-Forwarded-For": "198.51.100.7", "X-Real-IP": "6.6.6.6" });
    expect(sanitiseClientAddress(req, trusted)).toBe("198.51.100.7");
    expect(req.headers["x-forwarded-for"]).toBe("198.51.100.7");
    expect(req.headers["x-real-ip"]).toBeUndefined();
  });

  it("sets no X-Forwarded-For when the peer isn't an IP address", () => {
    const req = fakeRequest("", { "X-Forwarded-For": "1.2.3.4" });
    expect(sanitiseClientAddress(req, none)).toBeNull();
    expect(req.headers["x-forwarded-for"]).toBeUndefined();
    expect(req.rawHeaders).toEqual([]);
  });
});
