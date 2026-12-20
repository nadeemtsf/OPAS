/** UTC values for the launch-time field, whose label explicitly says UTC. */
export function utcLaunchTimeValue(iso: string): string {
  return new Date(iso).toISOString().slice(0, -1);
}

/** Retain the exact checked timestamp, including sub-millisecond precision. */
export function launchTimeForRequest(value: string, checkedIso: string | null): string {
  if (checkedIso && value === utcLaunchTimeValue(checkedIso)) {
    return checkedIso;
  }
  // datetime-local has no zone; this field represents UTC in every browser zone.
  return new Date(`${value}Z`).toISOString();
}

/** Human-readable UTC timestamp matching the launch-time field, e.g. "2026-12-19 14:05 UTC". */
export function formatUtc(iso: string): string {
  return `${new Date(iso).toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

/** UTC clock time only, e.g. "14:05 UTC". */
export function formatUtcTime(iso: string): string {
  return `${new Date(iso).toISOString().slice(11, 16)} UTC`;
}
