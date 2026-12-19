import type { ServerStatus } from "../hooks/useDebrisCatalog";
import { Banner } from "./Banner";

interface Props {
  status: ServerStatus;
  error: string | null;
  onRetry: () => void;
}

/** Explains backend cold starts and failures instead of showing an empty globe. */
export function ServerStatusBanner({ status, error, onRetry }: Props) {
  if (status === "waking") {
    return (
      <Banner tone="info">
        <span className="inline-block h-2 w-2 mr-2 rounded-full bg-blue-400 animate-pulse align-middle" />
        Waking up the OPAS server. The free-tier backend sleeps when idle and can take
        up to a minute to start. The debris catalog will appear automatically.
      </Banner>
    );
  }
  if (status === "error") {
    return (
      <Banner tone="error" action={{ label: "Retry", onClick: onRetry }}>
        Couldn't load the debris catalog. {error}
      </Banner>
    );
  }
  return null;
}
