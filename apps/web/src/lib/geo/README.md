# Brazil state shapes

`brazil-states.json` holds the outlines of Brazil's 27 federative units (26 states and the
Distrito Federal), used by the state maps on Overview, Sales and Delivery. It ships in the web
bundle, so drawing a map makes no external request.

- **Source:** Natural Earth, _Admin 1 – States, Provinces_, 1:10m cultural vectors, version
  5.1.1 (`ne_10m_admin_1_states_provinces.zip`, SHA-256
  `efc59726337323058f9446210adc96673179cd344e053666ee3d28cb58ba2b05`), downloaded from
  naturalearthdata.com on 2026-11-19.
- **Licence:** public domain. Natural Earth's terms say no permission is needed to use it; we
  credit it anyway: "Made with Natural Earth."
- **What changed:** kept only `iso_a2 = "BR"`; kept two fields, `code` (the UF code, from
  Natural Earth's `postal` field, matching the marts' `customer_state` codes) and `name`;
  simplified to 8% of the vertices with Visvalingam, keeping every state; coordinates rounded to
  3 decimal places. About 65 KB.
- **Rebuild:** download and unzip the source (the SHA-256 above) anywhere outside the repo, then
  `node scripts/build-brazil-shapes.mjs /path/to/ne_10m_admin_1_states_provinces.shp`.
  The script runs exactly `mapshaper@0.8.5` (MPL-2.0) on demand with `pnpm dlx`; it is not a
  dependency of the app and is never shipped. It then checks the output against the committed
  file's SHA-256, `d1bd238ed2c9c6f4b8eb9d3ac76d653ddf95ed93c9feb03cbc29278169638c9a`, and exits
  with an error if a rebuild differs (for example if one of mapshaper's own dependencies, which
  `pnpm dlx` resolves afresh, changed its output).
- **Checked by** `brazil-states.test.ts`: exactly 27 features whose codes are the 27 UF codes
  the app's filters and the marts use, DF included.
