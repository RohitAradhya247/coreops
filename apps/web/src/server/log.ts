import "server-only";

/**
 * Structured (JSON lines) logging for the web server. One object per line on stdout, the same
 * shape the API's structlog writes, so both can be read with the same tools.
 */

type Level = "debug" | "info" | "warning" | "error";

export function log(level: Level, event: string, fields: Record<string, unknown> = {}): void {
  const line = JSON.stringify({
    timestamp: new Date().toISOString(),
    level,
    logger: "coreops_web",
    event,
    ...fields,
  });
  process.stdout.write(`${line}\n`);
}
