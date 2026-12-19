import type { Threat } from "../types";

/** Escape text before it is interpolated into globe tooltip HTML. */
export function escapeHtml(value: string | number): string {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

const SEVERITY_COLORS: Record<string, string> = {
  CRITICAL: "#fca5a5",
  HIGH: "#fdba74",
  MODERATE: "#fde68a",
  LOW: "#6ee7b7",
};

const BOX_STYLE =
  "background: rgba(15,23,42,0.95); color: white; padding: 8px 12px; border-radius: 6px; " +
  "font-size: 11px; line-height: 1.6; font-family: ui-monospace, monospace; white-space: nowrap;";

export function threatLabel(t: Threat): string {
  const severity = t.severity
    ? `<div>Severity: <span style="color: ${SEVERITY_COLORS[t.severity] ?? "#fff"};">${escapeHtml(t.severity)}</span></div>`
    : "";
  return `
    <div style="${BOX_STYLE} border: 1px solid rgba(239,68,68,0.5);">
      <div style="font-weight: 600; color: #fca5a5; margin-bottom: 4px;">⚠ ${escapeHtml(t.name)}</div>
      <div style="color: #9ca3af;">NORAD ${escapeHtml(t.norad_id)}</div>
      <div>Altitude: <span style="color: #fff;">${t.altitude_km.toFixed(1)} km</span></div>
      <div>Miss distance: <span style="color: #fca5a5;">${t.distance_km.toFixed(1)} km</span></div>
      ${severity}
    </div>
  `;
}

export function launchPointLabel(lat: number, lon: number, altKm: number): string {
  return `
    <div style="${BOX_STYLE} border: 1px solid rgba(16,185,129,0.5);">
      <div style="font-weight: 600; color: #6ee7b7; margin-bottom: 4px;">▲ LAUNCH POINT</div>
      <div>Position: <span style="color: #fff;">${lat.toFixed(2)}°, ${lon.toFixed(2)}°</span></div>
      <div>Altitude: <span style="color: #fff;">${escapeHtml(altKm)} km</span></div>
    </div>
  `;
}
