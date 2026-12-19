import { useCallback, useEffect, useRef, useState } from "react";

export type ClockMode = "live" | "mission";

/**
 * Simulation clock for the globe.
 *
 * - live: wall-clock time, ticking once a second.
 * - mission: `launchMs + offsetS`, scrubbed by the user or played back at
 *   `speed`x real time until the end of the trajectory.
 */
export function useMissionClock(launchMs: number | null, durationS: number) {
  const [mode, setMode] = useState<ClockMode>("live");
  const [now, setNow] = useState(() => Date.now());
  const [offsetS, setOffsetS] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(120);
  const offsetRef = useRef(0);

  useEffect(() => {
    if (mode !== "live") return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [mode]);

  useEffect(() => {
    if (!playing) return;
    let last = performance.now();
    let frame = requestAnimationFrame(function step(ts) {
      const next = Math.min(durationS, offsetRef.current + ((ts - last) / 1000) * speed);
      last = ts;
      offsetRef.current = next;
      setOffsetS(next);
      if (next >= durationS) {
        setPlaying(false);
        return;
      }
      frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [playing, speed, durationS]);

  const seek = useCallback((seconds: number) => {
    offsetRef.current = seconds;
    setOffsetS(seconds);
  }, []);

  /** Switch to mission time at the start of the flight and play it. */
  const startMission = useCallback(() => {
    offsetRef.current = 0;
    setOffsetS(0);
    setMode("mission");
    setPlaying(true);
  }, []);

  const goLive = useCallback(() => {
    setPlaying(false);
    setMode("live");
    setNow(Date.now());
  }, []);

  const pause = useCallback(() => setPlaying(false), []);

  const togglePlay = useCallback(() => {
    if (offsetRef.current >= durationS) {
      offsetRef.current = 0;
      setOffsetS(0);
    }
    setPlaying((p) => !p);
  }, [durationS]);

  const timeMs = mode === "mission" && launchMs !== null ? launchMs + offsetS * 1000 : now;

  return { mode, timeMs, offsetS, playing, speed, setSpeed, seek, startMission, goLive, togglePlay, pause };
}
