import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

async function load(path) {
  const source = readFileSync(new URL(path, import.meta.url), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2023 },
  });
  return import(`data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`);
}

const { formatUtc, formatUtcTime } = await load("../src/utils/launchTime.ts");
// labels.ts only imports a type, which transpilation erases.
const { escapeHtml, threatLabel } = await load("../src/utils/labels.ts");

for (const zone of ["UTC", "Asia/Hebron", "America/Los_Angeles"]) {
  test(`window times render in UTC regardless of the viewer's zone (${zone})`, () => {
    const previous = process.env.TZ;
    process.env.TZ = zone;
    try {
      assert.equal(formatUtc("2026-12-19T23:30:00+00:00"), "2026-12-19 23:30 UTC");
      assert.equal(formatUtcTime("2026-12-19T23:30:00+00:00"), "23:30 UTC");
    } finally {
      process.env.TZ = previous;
    }
  });
}

test("object names are escaped before they reach tooltip HTML", () => {
  assert.equal(escapeHtml(`<img src=x onerror="x">&'`), "&lt;img src=x onerror=&quot;x&quot;&gt;&amp;&#39;");
  const html = threatLabel({
    name: "<b>DEB</b>", norad_id: 1, altitude_km: 400, distance_km: 3,
    location: { type: "Point", coordinates: [0, 0] }, severity: "CRITICAL",
  });
  assert.ok(html.includes("&lt;b&gt;DEB&lt;/b&gt;"));
  assert.ok(!html.includes("<b>DEB</b>"));
});
