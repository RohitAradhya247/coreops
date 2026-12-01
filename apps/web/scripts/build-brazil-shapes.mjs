// Builds src/lib/geo/brazil-states.json from Natural Earth's admin-1 states and provinces
// (public domain). See src/lib/geo/README.md for the source, version and licence.
//
//   node scripts/build-brazil-shapes.mjs /path/to/ne_10m_admin_1_states_provinces.shp
//
// Keeps Brazil's 27 federative units, simplifies the outlines (Visvalingam, keeping every
// state), keeps only the UF code and name, and writes GeoJSON with 3 decimal places (about
// 100 m, far finer than the map is drawn).
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

// The exact mapshaper release that produced the committed file. pnpm dlx resolves mapshaper's
// own dependencies afresh, so the output is also checked against the committed file's hash.
const MAPSHAPER = "mapshaper@0.8.5";
const EXPECTED_SHA256 = "d1bd238ed2c9c6f4b8eb9d3ac76d653ddf95ed93c9feb03cbc29278169638c9a";

const source = process.argv[2];
if (!source) {
  console.error(
    "usage: node scripts/build-brazil-shapes.mjs <ne_10m_admin_1_states_provinces.shp>",
  );
  process.exit(2);
}
const here = path.dirname(fileURLToPath(import.meta.url));
const out = path.resolve(here, "../src/lib/geo/brazil-states.json");
execFileSync(
  "pnpm",
  [
    // Run on demand at a pinned version, not a dev dependency: mapshaper pulls native build
    // dependencies that nothing else in the app needs.
    "dlx",
    MAPSHAPER,
    "-i",
    source,
    "-filter",
    'iso_a2 == "BR"',
    "-each",
    "code = postal",
    "-filter-fields",
    "code,name",
    "-simplify",
    "8%",
    "keep-shapes",
    "-o",
    out,
    "format=geojson",
    "precision=0.001",
    "force",
  ],
  { cwd: path.resolve(here, ".."), stdio: "inherit" },
);
const sha256 = createHash("sha256").update(readFileSync(out)).digest("hex");
console.log(`wrote ${out}\nsha256 ${sha256}`);
if (sha256 !== EXPECTED_SHA256) {
  console.error(
    `Differs from the committed file (expected ${EXPECTED_SHA256}). Check the source version and ` +
      `${MAPSHAPER}; if the change is intended, update EXPECTED_SHA256 and src/lib/geo/README.md.`,
  );
  process.exit(1);
}
