// @ts-check
/**
 * For make trace-check: reads /v1/sales/daily rows (JSON on stdin) and prints the Sales page's
 * headline AOV as JSON, using the page's own code (src/lib/format/numbers.ts, loaded with
 * Node's TypeScript type stripping).
 */
import { headlineAov } from "../src/lib/format/numbers.ts";

let input = "";
for await (const chunk of process.stdin) input += chunk;
process.stdout.write(`${JSON.stringify(headlineAov(JSON.parse(input)))}\n`);
