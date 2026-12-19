import type { ApproachRing, Threat, TrajectoryPoint } from "../types";

/** Seconds of playback on either side of a closest approach during which it is highlighted. */
export const APPROACH_HIGHLIGHT_S = 180;

/**
 * Position along a timed trajectory at `offsetS` seconds after launch,
 * linearly interpolated between waypoints (longitude across the antimeridian
 * takes the short way round). Returns null for untimed trajectories.
 */
export function positionAt(trajectory: TrajectoryPoint[], offsetS: number): TrajectoryPoint | null {
  if (trajectory.length === 0 || trajectory[0].t === undefined) return null;
  const last = trajectory[trajectory.length - 1];
  if (offsetS <= 0) return trajectory[0];
  if (offsetS >= (last.t ?? 0)) return last;

  let lo = 0;
  let hi = trajectory.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if ((trajectory[mid].t ?? 0) <= offsetS) lo = mid;
    else hi = mid;
  }
  const a = trajectory[lo];
  const b = trajectory[hi];
  const f = (offsetS - (a.t ?? 0)) / ((b.t ?? 0) - (a.t ?? 0));
  let dLng = b.lng - a.lng;
  if (dLng > 180) dLng -= 360;
  if (dLng < -180) dLng += 360;
  let lng = a.lng + f * dLng;
  if (lng > 180) lng -= 360;
  if (lng < -180) lng += 360;
  return { lat: a.lat + f * (b.lat - a.lat), lng, alt: a.alt + f * (b.alt - a.alt), t: offsetS };
}

/** Seconds after launch of each threat's closest approach. */
export function approachOffsetS(threat: Threat, launchIso: string): number | null {
  if (!threat.closest_approach_time) return null;
  return (Date.parse(threat.closest_approach_time) - Date.parse(launchIso)) / 1000;
}

/**
 * Rings for each close approach. During playback, intensity peaks as the
 * clock reaches the approach; otherwise approaches are marked faintly.
 */
export function approachRings(
  threats: Threat[],
  trajectory: TrajectoryPoint[],
  launchIso: string | null,
  playbackOffsetS: number | null,
): ApproachRing[] {
  if (!launchIso) return [];
  const rings: ApproachRing[] = [];
  for (const threat of threats) {
    const offset = approachOffsetS(threat, launchIso);
    if (offset === null || !threat.approach_location) continue;
    const at = positionAt(trajectory, offset);
    const intensity = playbackOffsetS === null
      ? 0.15
      : Math.max(0, 1 - Math.abs(playbackOffsetS - offset) / APPROACH_HIGHLIGHT_S);
    if (playbackOffsetS !== null && intensity === 0) continue;
    rings.push({
      norad_id: threat.norad_id,
      lat: threat.approach_location.lat,
      lng: threat.approach_location.lon,
      alt: at?.alt ?? 0,
      intensity,
    });
  }
  return rings;
}
