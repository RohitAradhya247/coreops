import type { NextConfig } from "next";

import { STATIC_SECURITY_HEADERS } from "./src/lib/security/headers";

const nextConfig: NextConfig = {
  // Self-contained server bundle for the production Docker image (run by server.mjs).
  output: "standalone",
  // Every page is per-user and dynamic (session cookie, CSP nonce), and forbidden() must run
  // before streaming starts to return a real 403, so static shells and partial prefetching
  // buy nothing here. See docs/plans/phase-3.md, section 3.
  cacheComponents: false,
  poweredByHeader: false,
  // The dev badge covers the sign-out button in screenshots.
  devIndicators: false,
  experimental: {
    // forbidden() and forbidden.tsx (experimental in Next 16).
    authInterrupts: true,
  },
  // proxy.ts sets the per-request CSP; these cover responses the proxy skips (static assets).
  async headers() {
    return [{ source: "/:path*", headers: STATIC_SECURITY_HEADERS }];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
