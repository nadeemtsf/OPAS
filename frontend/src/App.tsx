import { lazy, Suspense, useMemo, useState, useRef, useEffect } from "react";
import axios from "axios";

import type { FocusTarget, Threat, GlobePoint, TrajectoryPoint, SafeWindow, WindowDiagnostics } from "./types";
import { API_BASE, EARTH_RADIUS_KM, PRESETS } from "./constants";
import { generateReport } from "./utils/reportGenerator";
import { launchTimeForRequest, utcLaunchTimeValue } from "./utils/launchTime";
import { persistentAnalysis, cancelPersistentAnalysis, savedAnalysisParameters } from "./utils/persistentAnalysis";
import { readWindowStream } from "./utils/windowSearch";
import { http } from "./utils/http";
import { useDebrisCatalog } from "./hooks/useDebrisCatalog";
import { useLivePositions } from "./hooks/useLivePositions";
import { useMissionClock } from "./hooks/useMissionClock";
import { approachRings, APPROACH_HIGHLIGHT_S, approachOffsetS, positionAt } from "./utils/trajectory";
import { MissionTimeline } from "./components/MissionTimeline";
import { launchPointLabel, threatLabel } from "./utils/labels";
import { StatusBar } from "./components/StatusBar";
import { LeftSidebar } from "./components/LeftSidebar";
import { RightSidebar } from "./components/RightSidebar";
import { ServerStatusBanner } from "./components/ServerStatusBanner";

// Three.js + react-globe.gl are ~2 MB; load them after the UI shell renders.
const GlobeView = lazy(() => import("./components/GlobeView"));

export default function App() {
  const [restored] = useState(() => import.meta.env.VITE_PERSISTENT_JOBS === "1" ? savedAnalysisParameters(API_BASE) : null);
  const [preset, setPreset] = useState(0);
  const [targetLat, setTargetLat] = useState(restored?.target_lat ?? 28.573);
  const [targetLon, setTargetLon] = useState(restored?.target_lon ?? -80.649);
  const [targetAlt, setTargetAlt] = useState(restored?.target_alt ?? 400);
  const [inclination, setInclination] = useState(restored?.inclination ?? 51.6);
  const [launchTime, setLaunchTime] = useState("");
  const [status, setStatus] = useState<"safe" | "danger" | null>(null);
  const [threats, setThreats] = useState<Threat[]>([]);
  const [checkedCount, setCheckedCount] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [selectedThreat, setSelectedThreat] = useState<number | null>(null);
  const [customData, setCustomData] = useState<GlobePoint[]>([]);
  const [trajectory, setTrajectory] = useState<TrajectoryPoint[]>([]);
  const [safeWindows, setSafeWindows] = useState<SafeWindow[]>([]);
  const [findingWindows, setFindingWindows] = useState(false);
  const [windowSearchDone, setWindowSearchDone] = useState(false);
  const [windowSearchHours, setWindowSearchHours] = useState<number | null>(null);
  const [searchHoursInput, setSearchHoursInput] = useState(restored?.search_hours ?? 6);
  const [windowElapsed, setWindowElapsed] = useState<number | null>(null);
  const [windowSearchError, setWindowSearchError] = useState<string | null>(null);
  const [windowDiagnostics, setWindowDiagnostics] = useState<WindowDiagnostics | null>(null);
  const [collisionError, setCollisionError] = useState<string | null>(null);
  const checkedWindowTime = useRef<string | null>(null);
  const windowAbort = useRef<AbortController | null>(null);
  const windowStarted = useRef(0);

  useEffect(() => () => windowAbort.current?.abort(), []);
  useEffect(() => {
    if (!findingWindows) return;
    const timer = setInterval(() => setWindowElapsed(Math.round((performance.now()-windowStarted.current)/1000)), 1000);
    return () => clearInterval(timer);
  }, [findingWindows]);

  function clearResults() {
    setTrajectory([]);
    setCheckedLaunchIso(null);
    clock.goLive();
    setCustomData([]);
    setStatus(null);
    setThreats([]);
    setCheckedCount(null);
    setSafeWindows([]);
    setWindowSearchDone(false);
    setWindowDiagnostics(null);
    setWindowSearchError(null);
    setCollisionError(null);
    checkedWindowTime.current = null;
  }

  const catalog = useDebrisCatalog();
  const [checkedLaunchIso, setCheckedLaunchIso] = useState<string | null>(null);
  const durationS = trajectory.length ? trajectory[trajectory.length - 1].t ?? 0 : 0;
  const clock = useMissionClock(checkedLaunchIso ? Date.parse(checkedLaunchIso) : null, durationS);
  const live = useLivePositions(catalog.debris, clock.timeMs);
  const missionOffset = clock.mode === "mission" ? clock.offsetS : null;
  const vehicle = useMemo(
    () => (missionOffset === null ? null : positionAt(trajectory, missionOffset)),
    [trajectory, missionOffset],
  );
  const rings = useMemo(
    () => approachRings(threats, trajectory, checkedLaunchIso, missionOffset),
    [threats, trajectory, checkedLaunchIso, missionOffset],
  );
  const activeThreatIds = useMemo(() => {
    if (missionOffset === null || !checkedLaunchIso) return new Set<number>();
    return new Set(threats
      .filter((t) => {
        const offset = approachOffsetS(t, checkedLaunchIso);
        return offset !== null && Math.abs(missionOffset - offset) < APPROACH_HIGHLIGHT_S / 2;
      })
      .map((t) => t.norad_id));
  }, [threats, checkedLaunchIso, missionOffset]);
  const [focus, setFocus] = useState<FocusTarget | null>(null);
  const focusId = useRef(0);

  function flyTo(lat: number, lng: number, altitude: number, durationMs: number) {
    focusId.current += 1;
    setFocus({ id: focusId.current, lat, lng, altitude, durationMs });
  }

  function applyPreset(index: number) {
    clearResults();
    setPreset(index);
    const p = PRESETS[index];
    setTargetLat(p.lat);
    setTargetLon(p.lon);
    setTargetAlt(p.alt);
    setInclination(p.inc);
    setTrajectory([]);
    setStatus(null);
    setThreats([]);
    setCheckedCount(null);
    setSafeWindows([]);
    setWindowSearchDone(false);
    setWindowSearchHours(null);
    setWindowSearchError(null);
    checkedWindowTime.current = null;
    setSelectedThreat(null);
  }

  function rebuildPoints(threatList: Threat[]) {
    const pts: GlobePoint[] = [];

    for (const t of threatList) {
      const label = threatLabel(t);

      pts.push({
        lat: t.location.coordinates[1],
        lng: t.location.coordinates[0],
        alt: t.altitude_km / EARTH_RADIUS_KM,
        color: "#ef4444",
        label,
        radius: 0.6,
      });

      pts.push({
        lat: t.location.coordinates[1],
        lng: t.location.coordinates[0],
        alt: t.altitude_km / EARTH_RADIUS_KM,
        color: "#ef4444",
        label,
        radius: 2.0,
        opacity: 0.12,
      });
    }

    pts.push({
      lat: targetLat,
      lng: targetLon,
      alt: targetAlt / EARTH_RADIUS_KM,
      color: "#10b981",
      label: launchPointLabel(targetLat, targetLon, targetAlt),
      radius: 0.8,
    });

    setCustomData(pts);
  }

  async function runCollisionCheck(effectiveTime: string) {
    setLoading(true);
    setCollisionError(null);
    try {
      const params: Record<string, string | number> = {
        target_lat: targetLat,
        target_lon: targetLon,
        target_alt: targetAlt,
        inclination,
        launch_time: launchTimeForRequest(effectiveTime, checkedWindowTime.current),
      };
      const { data } = await http.get(`${API_BASE}/alert`, { params });
      setStatus(data.status);
      setThreats(data.threats);
      setCheckedCount(data.candidates_checked ?? null);
      const path: TrajectoryPoint[] = data.trajectory ?? [];
      setTrajectory(path);
      setSelectedThreat(null);
      rebuildPoints(data.threats);
      flyTo(targetLat, targetLon, 2, 1000);
      setCheckedLaunchIso(String(params.launch_time));
      // Replay the first orbit: vehicle and every object propagated together.
      if (path.length > 1 && path[path.length - 1].t !== undefined) clock.startMission();
      else clock.goLive();
    } catch (err) {
      const detail = axios.isAxiosError(err) ? err.response?.data?.detail : null;
      setCollisionError(typeof detail === "string" ? detail : "The collision check could not be completed. Check the request log.");
      setStatus(null);
      setThreats([]);
      setTrajectory([]);
    } finally {
      setLoading(false);
    }
  }

  async function checkCollision() {
    let effectiveTime = launchTime;
    if (!effectiveTime) {
      effectiveTime = utcLaunchTimeValue(new Date().toISOString());
      setLaunchTime(effectiveTime);
    }
    await runCollisionCheck(effectiveTime);
  }

  function focusThreat(t: Threat) {
    flyTo(t.location.coordinates[1], t.location.coordinates[0], 1, 800);
  }

  async function findSafeWindows() {
    setFindingWindows(true);
    setSafeWindows([]);
    setWindowSearchDone(false);
    setWindowSearchError(null);
    setWindowSearchHours(null);
    setWindowElapsed(null);
    setWindowDiagnostics(null);
    const controller = new AbortController();
    windowAbort.current = controller;
    const t0 = performance.now();
    windowStarted.current = t0;
    const parameters = { target_lat: targetLat, target_lon: targetLon, target_alt: targetAlt,
      inclination, search_hours: searchHoursInput };
    console.info("[OPAS] Window search started", parameters);
    try {
      const query = new URLSearchParams(Object.entries(parameters).map(([key, value]) => [key, String(value)]));
      let lastPhase = "";
      const progressHandler = (progress: WindowDiagnostics) => {
        setWindowDiagnostics(progress);
        if (progress.phase !== lastPhase || progress.phase === "complete") {
          console.info("[OPAS] Window search progress", progress);
          lastPhase = progress.phase;
        }
      };
      const data = import.meta.env.VITE_PERSISTENT_JOBS === "1"
        ? await persistentAnalysis(API_BASE, parameters, controller.signal, progressHandler)
        : await readWindowStream(await fetch(`${API_BASE}/safe-windows/stream?${query}`, { signal: controller.signal }), progressHandler);
      setSafeWindows(data.windows);
      setWindowDiagnostics(data.diagnostics);
      setWindowSearchHours(data.search_hours);
      setWindowSearchDone(true);
      console.info("[OPAS] Window verification completed", data);
    } catch (err) {
      setSafeWindows([]);
      const message = controller.signal.aborted ? "Search cancelled. No windows were accepted."
        : err instanceof Error ? err.message : "The window search could not be completed. Please retry.";
      setWindowSearchError(message);
      setWindowDiagnostics(previous => previous ? { ...previous, status: "incomplete" } : null);
      console.error("[OPAS] Window search incomplete", message);
    } finally {
      setWindowElapsed(Math.round((performance.now() - t0) / 1000));
      setFindingWindows(false);
      windowAbort.current = null;
    }
  }

  function applyWindow(iso: string) {
    const value = utcLaunchTimeValue(iso);
    checkedWindowTime.current = iso;
    setLaunchTime(value);
    runCollisionCheck(value);
  }

  function handleGenerateReport() {
    generateReport({ status, threats, targetLat, targetLon, targetAlt, inclination, launchTime, checkedCount });
  }


  return (
    <div className="flex flex-col min-h-screen md:h-screen bg-gray-950 text-gray-100 md:overflow-hidden">
      <StatusBar
        status={status}
        threatCount={threats.length}
        checkedCount={checkedCount}
        serverStatus={catalog.status}
        catalogSize={catalog.debris.length}
      />

      <div className="flex flex-col md:flex-row flex-1 min-h-0">
        <LeftSidebar
          preset={preset}
          targetLat={targetLat}
          targetLon={targetLon}
          targetAlt={targetAlt}
          inclination={inclination}
          launchTime={launchTime}
          loading={loading}
          status={status}
          searchHoursInput={searchHoursInput}
          findingWindows={findingWindows}
          safeWindows={safeWindows}
          windowSearchDone={windowSearchDone}
          windowSearchHours={windowSearchHours}
          windowElapsed={windowElapsed}
          windowSearchError={windowSearchError}
          windowDiagnostics={windowDiagnostics}
          collisionError={collisionError}
          onPresetChange={applyPreset}
          onLatChange={(v) => { clearResults(); setTargetLat(v); setPreset(0); }}
          onLonChange={(v) => { clearResults(); setTargetLon(v); setPreset(0); }}
          onAltChange={(v) => { clearResults(); setTargetAlt(v); setPreset(0); }}
          onIncChange={(v) => { clearResults(); setInclination(v); setPreset(0); }}
          onLaunchTimeChange={(value) => {
            checkedWindowTime.current = null;
            setLaunchTime(value);
          }}
          onSearchHoursChange={setSearchHoursInput}
          onCheckCollision={checkCollision}
          onFindSafeWindows={findSafeWindows}
          onApplyWindow={applyWindow}
          onCancelWindowSearch={() => {
            if (import.meta.env.VITE_PERSISTENT_JOBS === "1") {
              void cancelPersistentAnalysis(API_BASE).then(() => { windowAbort.current?.abort(); setWindowSearchError(null); })
                .catch(error => setWindowSearchError(String(error)));
            } else windowAbort.current?.abort();
          }}
        />

        <main className="relative flex-1 min-w-0 min-h-[60vh] md:min-h-0 overflow-hidden">
          <div className="absolute top-3 inset-x-3 z-10 md:max-w-lg md:mx-auto">
            <ServerStatusBanner status={catalog.status} error={catalog.error} onRetry={catalog.retry} />
          </div>
          <Suspense
            fallback={
              <div className="absolute inset-0 flex items-center justify-center text-xs text-gray-500">
                Loading 3D globe…
              </div>
            }
          >
            <GlobeView
              debris={catalog.debris}
              markers={customData}
              trajectory={trajectory}
              focus={focus}
              live={live}
              vehicle={vehicle}
              rings={rings}
              followVehicle={clock.mode === "mission" && clock.playing}
            />
          </Suspense>
          {checkedLaunchIso && durationS > 0 && (
            <div className="absolute bottom-3 inset-x-3 z-10 md:max-w-2xl md:mx-auto">
              <MissionTimeline
                mode={clock.mode}
                launchIso={checkedLaunchIso}
                durationS={durationS}
                offsetS={clock.offsetS}
                playing={clock.playing}
                speed={clock.speed}
                threats={threats}
                onSeek={clock.seek}
                onJumpToApproach={(noradId, offsetS) => {
                  clock.pause();
                  clock.seek(Math.max(0, offsetS - 20));
                  const threat = threats.find((t) => t.norad_id === noradId);
                  if (threat?.approach_location) {
                    flyTo(threat.approach_location.lat, threat.approach_location.lon, 1.2, 1200);
                    setSelectedThreat(noradId);
                  }
                }}
                onTogglePlay={clock.togglePlay}
                onSpeedChange={clock.setSpeed}
                onStartMission={clock.startMission}
                onGoLive={clock.goLive}
              />
            </div>
          )}
        </main>

        {threats.length > 0 && (
          <RightSidebar
            threats={threats}
            activeThreatIds={activeThreatIds}
            selectedThreat={selectedThreat}
            onSelectThreat={setSelectedThreat}
            onFocusThreat={focusThreat}
            onGenerateReport={handleGenerateReport}
          />
        )}
      </div>
    </div>
  );
}
