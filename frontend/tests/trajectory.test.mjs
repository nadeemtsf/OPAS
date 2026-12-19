import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

const source = readFileSync(new URL("../src/utils/trajectory.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2023 },
});
const { positionAt, approachRings, APPROACH_HIGHLIGHT_S } = await import(
  `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`
);

const trajectory = [
  { lat: 0, lng: 170, alt: 0, t: 0 },
  { lat: 10, lng: -170, alt: 0.06, t: 100 },
  { lat: 20, lng: -160, alt: 0.06, t: 200 },
];

test("interpolates between waypoints and clamps to the ends", () => {
  assert.deepEqual(positionAt(trajectory, -5), trajectory[0]);
  assert.deepEqual(positionAt(trajectory, 999), trajectory[2]);
  const mid = positionAt(trajectory, 150);
  assert.equal(mid.lat, 15);
  assert.equal(mid.lng, -165);
  assert.equal(mid.t, 150);
});

test("crosses the antimeridian the short way", () => {
  const p = positionAt(trajectory, 50);
  assert.equal(p.lat, 5);
  assert.ok(Math.abs(Math.abs(p.lng) - 180) < 1e-9, `lng ${p.lng}`);
});

test("untimed trajectories have no playback position", () => {
  assert.equal(positionAt([{ lat: 0, lng: 0, alt: 0 }], 10), null);
});

const launch = "2026-12-19T15:00:00Z";
const threat = {
  name: "DEB", norad_id: 1, altitude_km: 400, distance_km: 3,
  location: { type: "Point", coordinates: [-160, 20] },
  approach_location: { lat: 20, lon: -160 },
  closest_approach_time: "2026-12-19T15:03:20Z", // T+200 s
};

test("approach rings peak at the closest approach and fade out", () => {
  assert.equal(approachRings([threat], trajectory, launch, 200)[0].intensity, 1);
  const half = approachRings([threat], trajectory, launch, 200 - APPROACH_HIGHLIGHT_S / 2)[0];
  assert.ok(Math.abs(half.intensity - 0.5) < 1e-9);
  assert.deepEqual(approachRings([threat], trajectory, launch, 0), []);
  assert.equal(approachRings([threat], trajectory, launch, null)[0].intensity, 0.15);
  assert.equal(approachRings([threat], trajectory, launch, 200)[0].alt, 0.06);
});
