// @ts-check
/**
 * Which address is the browser? Used by server.mjs on every request, before Next.js sees it.
 *
 * Why this exists: Next 16 sets `x-forwarded-for` from the socket only when the request has
 * none (`??=` in base-server.js), so a header the browser sends passes straight through and app
 * code can't tell it from the real address. So the custom server removes EVERY client-address
 * header and sets `X-Forwarded-For` to exactly one address it vouches for:
 *   - the socket peer, unless the peer is a trusted proxy (WEB_TRUSTED_PROXIES);
 *   - for a trusted peer, the nearest address in its X-Forwarded-For chain that isn't itself a
 *     trusted proxy (walking from the right, the way the API's client_ip() does).
 * Plain ESM with JSDoc types, so server.mjs can import it without a build step.
 * See docs/plans/phase-3.md, section 1.
 */

import { isIP } from "node:net";

/** Headers that can claim a client address. All are removed before Next sees the request. */
export const CLIENT_ADDRESS_HEADERS = Object.freeze([
  "x-forwarded-for",
  "x-real-ip",
  "forwarded",
  "forwarded-for",
  "x-forwarded",
  "x-original-forwarded-for",
  "true-client-ip",
  "cf-connecting-ip",
  "fastly-client-ip",
  "x-client-ip",
  "x-cluster-client-ip",
  "x-appengine-user-ip",
  "akamai-origin-hop",
]);

const MAPPED_DOTTED = /^::ffff:(\d{1,3}(?:\.\d{1,3}){3})$/;
const MAPPED_HEX = /^::ffff:([0-9a-f]{1,4}):([0-9a-f]{1,4})$/;

/**
 * One canonical spelling of an IP address, or null if it isn't one.
 * Accepts `[v6]`, `[v6]:port`, `v4:port` and zone ids (`fe80::1%eth0`); IPv4-mapped IPv6
 * (`::ffff:203.0.113.5` or `::ffff:cb00:7105`) becomes plain IPv4.
 * @param {string | null | undefined} value
 * @returns {string | null}
 */
export function normaliseAddress(value) {
  if (typeof value !== "string") return null;
  let text = value.trim().toLowerCase();
  if (text === "") return null;
  const bracketed = text.match(/^\[([^\]]+)\](?::\d+)?$/);
  if (bracketed) text = bracketed[1];
  else if (/^\d{1,3}(?:\.\d{1,3}){3}:\d+$/.test(text)) text = text.slice(0, text.lastIndexOf(":"));
  text = text.replace(/%.*$/, "");
  const version = isIP(text);
  if (version === 4) return text;
  if (version !== 6) return null;
  const dotted = text.match(MAPPED_DOTTED);
  if (dotted) return isIP(dotted[1]) === 4 ? dotted[1] : null;
  const hex = text.match(MAPPED_HEX);
  if (hex) {
    const high = parseInt(hex[1], 16);
    const low = parseInt(hex[2], 16);
    return [high >> 8, high & 255, low >> 8, low & 255].join(".");
  }
  return text;
}

/**
 * Loopback is always trusted: only processes inside the web container can connect on it, and
 * Next.js itself calls back into the server over loopback (for example, rendering the page a
 * Server Action redirects to), carrying the X-Forwarded-For this module already set.
 */
export const LOOPBACK = Object.freeze(["127.0.0.1", "::1"]);

/**
 * WEB_TRUSTED_PROXIES ("10.0.0.5, 10.0.0.6") as a set of canonical addresses, plus loopback.
 * Throws on an entry that isn't an IP address, so a typo stops the server rather than
 * trusting nothing.
 * @param {string | undefined} value
 * @returns {Set<string>}
 */
export function parseTrustedProxies(value) {
  const trusted = new Set(LOOPBACK);
  for (const item of (value ?? "").split(",")) {
    if (item.trim() === "") continue;
    const address = normaliseAddress(item);
    if (address === null)
      throw new Error(`WEB_TRUSTED_PROXIES: "${item.trim()}" is not an IP address`);
    trusted.add(address);
  }
  return trusted;
}

/**
 * @param {string | string[] | undefined} header
 * @returns {string[]}
 */
function hopsOf(header) {
  const values = Array.isArray(header) ? header : header === undefined ? [] : [header];
  return values
    .flatMap((v) => v.split(","))
    .map((h) => h.trim())
    .filter((h) => h !== "");
}

/**
 * The client's address, or null when the socket peer isn't an IP address.
 * @param {string | undefined} peer socket.remoteAddress
 * @param {string | string[] | undefined} forwardedFor the incoming X-Forwarded-For value(s)
 * @param {Set<string>} trusted
 * @returns {string | null}
 */
export function resolveClientAddress(peer, forwardedFor, trusted) {
  const peerAddress = normaliseAddress(peer);
  if (peerAddress === null || !trusted.has(peerAddress)) return peerAddress;
  let nearest = peerAddress;
  for (const hop of hopsOf(forwardedFor).reverse()) {
    const address = normaliseAddress(hop);
    if (address === null) return nearest; // garbage in the chain: stop at the last good hop
    if (!trusted.has(address)) return address;
    nearest = address;
  }
  return nearest;
}

/**
 * Rewrite a Node request in place: drop every client-address header, then set
 * X-Forwarded-For to exactly the resolved address. Returns that address.
 * @param {import("node:http").IncomingMessage} req
 * @param {Set<string>} trusted
 * @returns {string | null}
 */
export function sanitiseClientAddress(req, trusted) {
  const address = resolveClientAddress(
    req.socket?.remoteAddress,
    req.headers["x-forwarded-for"],
    trusted,
  );
  for (const name of CLIENT_ADDRESS_HEADERS) delete req.headers[name];
  // rawHeaders is a flat [name, value, name, value, ...] list; keep it in step with headers.
  const raw = [];
  for (let i = 0; i + 1 < req.rawHeaders.length; i += 2) {
    if (!CLIENT_ADDRESS_HEADERS.includes(req.rawHeaders[i].toLowerCase())) {
      raw.push(req.rawHeaders[i], req.rawHeaders[i + 1]);
    }
  }
  if (address !== null) {
    req.headers["x-forwarded-for"] = address;
    raw.push("X-Forwarded-For", address);
  }
  req.rawHeaders.splice(0, req.rawHeaders.length, ...raw);
  return address;
}
