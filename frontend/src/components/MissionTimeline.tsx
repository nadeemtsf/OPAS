import type { ClockMode } from "../hooks/useMissionClock";
import type { Threat } from "../types";

interface Props {
  mode: ClockMode;
  launchIso: string;
  durationS: number;
  offsetS: number;
  playing: boolean;
  speed: number;
  threats: Threat[];
  onSeek: (seconds: number) => void;
  /** Jump to a few seconds before a threat's closest approach and show it. */
  onJumpToApproach: (noradId: number, offsetS: number) => void;
  onTogglePlay: () => void;
  onSpeedChange: (speed: number) => void;
  onStartMission: () => void;
  onGoLive: () => void;
}

const SPEEDS = [30, 120, 600];

function formatOffset(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  return `T+${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

/** Scrub or play back the first orbit; tick marks show each close approach. */
export function MissionTimeline(props: Props) {
  const launchMs = Date.parse(props.launchIso);
  const simIso = new Date(launchMs + props.offsetS * 1000).toISOString();
  const approaches = props.threats
    .filter((t) => t.closest_approach_time)
    .map((t) => ({
      id: t.norad_id,
      name: t.name,
      offset: (Date.parse(t.closest_approach_time!) - launchMs) / 1000,
    }))
    .filter((a) => a.offset >= 0 && a.offset <= props.durationS);

  if (props.mode === "live") {
    return (
      <div className="flex items-center justify-between gap-3 rounded-lg border border-gray-700/60 bg-gray-900/85 backdrop-blur px-4 py-2.5 text-xs">
        <span className="text-gray-400">
          <span className="inline-block h-2 w-2 mr-2 rounded-full bg-emerald-400 align-middle" aria-hidden="true" />
          Showing objects at their current positions
        </span>
        <button
          type="button"
          onClick={props.onStartMission}
          className="rounded bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 font-semibold transition cursor-pointer"
        >
          ▶ Replay mission
        </button>
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-gray-700/60 bg-gray-900/85 backdrop-blur px-4 py-3 text-xs">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-3">
        <button
          type="button"
          onClick={props.onTogglePlay}
          aria-label={props.playing ? "Pause mission playback" : "Play mission"}
          className="h-8 w-8 shrink-0 rounded-full bg-emerald-600 hover:bg-emerald-500 font-bold transition cursor-pointer"
        >
          {props.playing ? "❚❚" : "▶"}
        </button>
        <div className="font-mono">
          <div className="text-emerald-300 text-sm">{formatOffset(props.offsetS)}</div>
          <div className="text-[10px] text-gray-500">{simIso.slice(0, 19).replace("T", " ")} UTC</div>
        </div>
        <div className="relative min-w-0 basis-full order-last sm:order-none sm:basis-0 sm:flex-1">
          <input
            type="range"
            min={0}
            max={props.durationS}
            step={1}
            value={props.offsetS}
            onChange={(e) => props.onSeek(Number(e.target.value))}
            aria-label="Mission time"
            className="w-full accent-emerald-500 cursor-pointer"
          />
          {approaches.map((a) => (
            <button
              type="button"
              key={a.id}
              title={`Closest approach: ${a.name} at ${formatOffset(a.offset)}`}
              aria-label={`Jump to closest approach with ${a.name}`}
              onClick={() => props.onJumpToApproach(a.id, a.offset)}
              className="absolute -top-2.5 h-2.5 w-1 -translate-x-1/2 rounded-sm bg-red-500 hover:bg-red-300 cursor-pointer"
              style={{ left: `${(a.offset / props.durationS) * 100}%` }}
            />
          ))}
        </div>
        <select
          value={props.speed}
          onChange={(e) => props.onSpeedChange(Number(e.target.value))}
          aria-label="Playback speed"
          className="ml-auto sm:ml-0 rounded bg-gray-800 border border-gray-700 px-1.5 py-1 text-[11px]"
        >
          {SPEEDS.map((s) => (
            <option key={s} value={s}>{s}×</option>
          ))}
        </select>
        <button
          type="button"
          onClick={props.onGoLive}
          className="text-gray-400 hover:text-white underline cursor-pointer"
        >
          Live
        </button>
      </div>
    </div>
  );
}
