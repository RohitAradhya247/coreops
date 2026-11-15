import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

/** Plan section 8: chart colours come only from src/lib/theme/tokens.ts. */
const DIR = path.resolve(process.cwd(), "src/components/charts");
const COLOUR_LITERAL = /#[0-9a-f]{3,8}\b|\brgba?\(|\bhsla?\(|\boklch\(/i;

describe("chart code", () => {
  const files = readdirSync(DIR).filter((f) => /\.(ts|tsx)$/.test(f) && !f.endsWith(".test.ts"));

  it("has files to check", () => {
    expect(files.length).toBeGreaterThan(3);
  });

  it.each(files)("%s has no colour literals", (file) => {
    const offending = readFileSync(path.join(DIR, file), "utf8")
      .split("\n")
      .map((line, i) => [i + 1, line] as const)
      .filter(([, line]) => COLOUR_LITERAL.test(line));
    expect(offending).toEqual([]);
  });
});
