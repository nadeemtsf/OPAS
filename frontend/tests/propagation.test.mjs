import assert from "node:assert/strict";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

// Transpile into node_modules/.cache so the bare "satellite.js" import resolves.
const source = readFileSync(new URL("../src/utils/propagation.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2023 },
});
const dir = new URL("../node_modules/.cache/opas-tests/", import.meta.url);
mkdirSync(dir, { recursive: true });
const file = new URL("propagation.mjs", dir);
writeFileSync(file, outputText);
const { buildSatrecs, propagateAll } = await import(file.href);

const ISS = [
  25544,
  "1 25544U 98067A   08264.51782528 -.00002182  00000-0 -11606-4 0  2927",
  "2 25544  51.6416 247.4627 0006703 130.5360 325.0288 15.72125391563537",
];

// Reference subpoints from the backend's Skyfield propagation of the same TLE.
const SKYFIELD = [
  { time: Date.UTC(2008, 8, 20, 12, 25, 40), lat: 51.4645, lng: 160.1348, alt: 355.097 },
  { time: Date.UTC(2008, 8, 20, 13, 0, 40), lat: -39.1502, lng: -87.7715, alt: 366.454 },
];

for (const ref of SKYFIELD) {
  test(`browser SGP4 matches Skyfield at ${new Date(ref.time).toISOString()}`, () => {
    const [lat, lng, alt] = propagateAll(buildSatrecs([25544], [ISS]), ref.time);
    assert.ok(Math.abs(lat - ref.lat) < 0.05, `lat ${lat} vs ${ref.lat}`);
    assert.ok(Math.abs(lng - ref.lng) < 0.05, `lng ${lng} vs ${ref.lng}`);
    assert.ok(Math.abs(alt - ref.alt) < 2, `alt ${alt} vs ${ref.alt}`);
  });
}

test("output stays aligned with the display order; missing or bad elements are NaN", () => {
  const bad = [42, "garbage", "garbage"];
  const out = propagateAll(buildSatrecs([7, 25544, 42], [ISS, bad]), SKYFIELD[0].time);
  assert.equal(out.length, 9);
  assert.ok(Number.isNaN(out[0]));          // NORAD 7: no elements served
  assert.ok(Number.isFinite(out[3]));       // ISS
  assert.ok(Number.isNaN(out[6]));          // NORAD 42: unparsable TLE
});
