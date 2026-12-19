import { eciToGeodetic, gstime, propagate, twoline2satrec, type SatRec } from "satellite.js";

/** [norad_id, TLE line 1, TLE line 2] as served by GET /debris/elements. */
export type ElementRow = [number, string, string];

const RAD_TO_DEG = 180 / Math.PI;

/**
 * Build SGP4 records aligned with `order` (the NORAD IDs of the displayed
 * catalogue). Objects without usable elements get `null` and are reported
 * as NaN positions, so indices always match the rendered instances.
 */
export function buildSatrecs(order: ArrayLike<number>, elements: ElementRow[]): (SatRec | null)[] {
  const byId = new Map<number, ElementRow>();
  for (const row of elements) byId.set(row[0], row);
  const out: (SatRec | null)[] = new Array(order.length);
  for (let i = 0; i < order.length; i++) {
    const row = byId.get(order[i]);
    if (!row) {
      out[i] = null;
      continue;
    }
    try {
      out[i] = twoline2satrec(row[1], row[2]);
    } catch {
      out[i] = null;
    }
  }
  return out;
}

/**
 * Propagate every record to `timeMs` (Unix ms) and return geodetic positions
 * as a flat [lat°, lng°, alt km, ...] array. Failed or decayed objects are NaN.
 */
export function propagateAll(satrecs: (SatRec | null)[], timeMs: number): Float32Array {
  const date = new Date(timeMs);
  const gmst = gstime(date);
  const out = new Float32Array(satrecs.length * 3).fill(Number.NaN);
  for (let i = 0; i < satrecs.length; i++) {
    const satrec = satrecs[i];
    if (!satrec) continue;
    const pv = propagate(satrec, date);
    if (!pv) continue;
    const geo = eciToGeodetic(pv.position, gmst);
    if (!Number.isFinite(geo.height) || geo.height < 0) continue;
    out[i * 3] = geo.latitude * RAD_TO_DEG;
    out[i * 3 + 1] = geo.longitude * RAD_TO_DEG;
    out[i * 3 + 2] = geo.height;
  }
  return out;
}
