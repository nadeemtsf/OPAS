import type { ReactNode } from "react";

type Tone = "info" | "warning" | "error";

const TONES: Record<Tone, string> = {
  info: "bg-blue-950/60 border-blue-800/50 text-blue-200",
  warning: "bg-yellow-950/60 border-yellow-800/50 text-yellow-200",
  error: "bg-red-950/60 border-red-800/50 text-red-200",
};

interface Props {
  tone: Tone;
  children: ReactNode;
  action?: { label: string; onClick: () => void };
  onDismiss?: () => void;
}

export function Banner({ tone, children, action, onDismiss }: Props) {
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`flex items-start gap-3 rounded border px-3 py-2 text-xs leading-relaxed ${TONES[tone]}`}
    >
      <div className="flex-1">{children}</div>
      {action && (
        <button
          type="button"
          onClick={action.onClick}
          className="shrink-0 rounded bg-white/10 px-2 py-0.5 font-semibold hover:bg-white/20 transition cursor-pointer"
        >
          {action.label}
        </button>
      )}
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss"
          className="shrink-0 opacity-70 hover:opacity-100 cursor-pointer"
        >
          ✕
        </button>
      )}
    </div>
  );
}
