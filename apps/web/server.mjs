// @ts-check
/**
 * CoreOps web server: Next.js behind a thin HTTP server that fixes the client address.
 *
 * Next 16 passes a browser-sent X-Forwarded-For straight through, so before Next sees a request
 * we strip every client-address header and set X-Forwarded-For to exactly one address
 * (src/server/client-address.mjs). Everything else is Next's own request handler.
 *
 * Production runs from the standalone build like its generated server.js does: the config comes
 * from .next/required-server-files.json, NODE_ENV=production, HOSTNAME/PORT as `next start`
 * reads them. Development runs `next dev` (Turbopack) in-process.
 */

import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { parseTrustedProxies, sanitiseClientAddress } from "./src/server/client-address.mjs";

const dir = path.dirname(fileURLToPath(import.meta.url));
const dev = process.env.NODE_ENV !== "production";
const hostname = process.env.HOSTNAME || "0.0.0.0";
const port = Number.parseInt(process.env.PORT ?? "", 10) || 3000;
const SHUTDOWN_GRACE_MS = 10_000;

/** @param {string} event @param {Record<string, unknown>} [fields] */
function log(event, fields = {}) {
  const line = {
    timestamp: new Date().toISOString(),
    level: "info",
    logger: "coreops_web",
    event,
    ...fields,
  };
  process.stdout.write(`${JSON.stringify(line)}\n`);
}

/** Refuse an insecure session cookie in production unless explicitly allowed (local e2e only). */
function checkCookieSetting() {
  const insecure = process.env.SESSION_COOKIE_SECURE === "false";
  if (!dev && insecure && process.env.ALLOW_INSECURE_SESSION_COOKIE !== "true") {
    throw new Error(
      "SESSION_COOKIE_SECURE=false in production. Serve over HTTPS, or set " +
        "ALLOW_INSECURE_SESSION_COOKIE=true for a local plain-http test stack only.",
    );
  }
}

/** The standalone build's config, set the way its generated server.js sets it. */
function loadStandaloneConfig() {
  const file = path.join(dir, ".next", "required-server-files.json");
  const { config } = JSON.parse(readFileSync(file, "utf8"));
  process.env.__NEXT_PRIVATE_STANDALONE_CONFIG = JSON.stringify(config);
  return config;
}

async function main() {
  checkCookieSetting();
  const trusted = parseTrustedProxies(process.env.WEB_TRUSTED_PROXIES);
  const conf = dev ? undefined : loadStandaloneConfig();
  const { default: next } = await import("next");
  const app = next({ dev, dir, hostname, port, conf, turbopack: dev });
  const handle = app.getRequestHandler();
  await app.prepare();

  const server = createServer((req, res) => {
    sanitiseClientAddress(req, trusted);
    void handle(req, res);
  });
  const keepAlive = Number.parseInt(process.env.KEEP_ALIVE_TIMEOUT ?? "", 10);
  if (Number.isFinite(keepAlive) && keepAlive >= 0) server.keepAliveTimeout = keepAlive;

  let stopping = false;
  /** @param {NodeJS.Signals} signal */
  const shutdown = (signal) => {
    if (stopping) return;
    stopping = true;
    log("web_server_stopping", { signal });
    // Stop accepting, let in-flight requests finish, close idle keep-alive sockets.
    server.close(() => {
      log("web_server_stopped");
      process.exit(0);
    });
    server.closeIdleConnections();
    setTimeout(() => {
      server.closeAllConnections();
      process.exit(0);
    }, SHUTDOWN_GRACE_MS).unref();
  };
  process.on("SIGTERM", shutdown);
  process.on("SIGINT", shutdown);

  server.listen(port, hostname, () => {
    log("web_server_started", { hostname, port, dev, trusted_proxies: trusted.size });
  });
}

main().catch((error) => {
  process.stderr.write(
    `${error instanceof Error ? (error.stack ?? error.message) : String(error)}\n`,
  );
  process.exit(1);
});
