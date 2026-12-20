import type { ServerStatus } from "../hooks/useDebrisCatalog";

interface Props {
  status: "safe" | "danger" | null;
  threatCount: number;
  checkedCount: number | null;
  serverStatus: ServerStatus;
  catalogSize: number;
}

const SERVER_INDICATOR: Record<ServerStatus, { dot: string; label: string }> = {
  loading: { dot: "bg-gray-400 animate-pulse", label: "Connecting" },
  waking: { dot: "bg-blue-400 animate-pulse", label: "Waking server" },
  ready: { dot: "bg-emerald-400", label: "Live" },
  error: { dot: "bg-red-500", label: "Offline" },
};

export function StatusBar({ status, threatCount, checkedCount, serverStatus, catalogSize }: Props) {
  const indicator = SERVER_INDICATOR[serverStatus];

  return (
    <header className="h-12 shrink-0 bg-gray-900/95 border-b border-gray-800 px-5 flex items-center justify-between z-20">
      <div className="flex items-center gap-4">
        <h1 className="text-sm font-bold tracking-widest text-white">OPAS</h1>
        <span className="text-[10px] text-gray-500 uppercase tracking-widest hidden sm:inline">
          Orbital Proximity Alert System
        </span>
      </div>
      <div className="flex items-center gap-3">
        {status && (
          <div
            className={`px-3 py-1 rounded text-xs font-bold uppercase tracking-wider ${
              status === "safe"
                ? "bg-green-900/60 text-green-400"
                : "bg-red-900/60 text-red-400"
            }`}
          >
            {status}
            {threatCount > 0 && ` · ${threatCount} risk${threatCount > 1 ? "s" : ""}`}
          </div>
        )}
        {checkedCount !== null && (
          <span className="text-[10px] text-gray-500 hidden sm:inline">
            {checkedCount.toLocaleString()} checked
          </span>
        )}
        <span
          className="flex items-center gap-1.5 text-[10px] text-gray-400"
          title={serverStatus === "ready" ? `${catalogSize.toLocaleString()} tracked objects loaded` : undefined}
        >
          <span className={`h-2 w-2 rounded-full ${indicator.dot}`} aria-hidden="true" />
          {indicator.label}
          {serverStatus === "ready" && (
            <span className="text-gray-500 hidden sm:inline">· {catalogSize.toLocaleString()} objects</span>
          )}
        </span>
      </div>
    </header>
  );
}
