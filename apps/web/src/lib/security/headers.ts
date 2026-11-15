/**
 * Security headers for the web app (docs/plans/phase-3.md, section 10).
 *
 * The CSP needs a fresh nonce per request, so proxy.ts builds it with buildCsp(). The static
 * headers are also set from next.config.ts for responses the proxy skips (static assets).
 */

export interface HeaderPair {
  key: string;
  value: string;
}

export const STATIC_SECURITY_HEADERS: HeaderPair[] = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  // Filter values live in URLs; they stay on this site.
  { key: "Referrer-Policy", value: "same-origin" },
  // Older browsers; the CSP's frame-ancestors is the real control.
  { key: "X-Frame-Options", value: "DENY" },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
  },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  { key: "Cross-Origin-Resource-Policy", value: "same-origin" },
];

export interface CspOptions {
  nonce: string;
  /** next dev needs 'unsafe-eval' (React debugging) and the HMR websocket. */
  dev: boolean;
}

/** The Content-Security-Policy header value for one request. */
export function buildCsp({ nonce, dev }: CspOptions): string {
  const directives: Record<string, string[]> = {
    "default-src": ["'self'"],
    "script-src": [
      "'self'",
      `'nonce-${nonce}'`,
      "'strict-dynamic'",
      ...(dev ? ["'unsafe-eval'"] : []),
    ],
    // <style> elements need the nonce. Style ATTRIBUTES are allowed: React style props and
    // ECharts tooltips set them, and they can't run script. A deliberate, documented concession.
    // Dev only: next dev injects <style> tags for hot reload without a nonce, so dev allows
    // inline styles (a nonce would make browsers ignore 'unsafe-inline').
    "style-src-elem": dev ? ["'self'", "'unsafe-inline'"] : ["'self'", `'nonce-${nonce}'`],
    "style-src-attr": ["'unsafe-inline'"],
    "img-src": ["'self'", "data:", "blob:"],
    "font-src": ["'self'"],
    "connect-src": ["'self'", ...(dev ? ["ws:", "wss:"] : [])],
    "frame-ancestors": ["'none'"],
    "form-action": ["'self'"],
    "base-uri": ["'none'"],
    "object-src": ["'none'"],
  };
  return Object.entries(directives)
    .map(([name, values]) => `${name} ${values.join(" ")}`)
    .join("; ");
}

/** A random, single-use nonce (base64 of 16 random bytes). */
export function makeNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  let binary = "";
  for (const b of bytes) binary += String.fromCharCode(b);
  return btoa(binary);
}
