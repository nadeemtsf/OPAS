import { useCallback, useEffect, useState } from "react";
import { API_BASE } from "../constants";
import type { Debris } from "../types";
import { describeError, http } from "../utils/http";

/**
 * - `loading`: request in flight
 * - `waking`:  request is taking a while (backend cold start)
 * - `ready`:   catalog loaded
 * - `error`:   request failed; `error` holds a user-facing message
 */
export type ServerStatus = "loading" | "waking" | "ready" | "error";

/** After this long without a response, assume the backend is cold-starting. */
const WAKING_THRESHOLD_MS = 4_000;

export function useDebrisCatalog() {
  const [debris, setDebris] = useState<Debris[]>([]);
  const [status, setStatus] = useState<ServerStatus>("loading");
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const wakingTimer = setTimeout(
      () => setStatus((s) => (s === "loading" ? "waking" : s)),
      WAKING_THRESHOLD_MS,
    );

    http
      .get<{ count: number; debris: Debris[] }>(`${API_BASE}/debris`, {
        signal: controller.signal,
        // The free-tier backend can take ~1 min to cold-start.
        timeout: 90_000,
      })
      .then(({ data }) => {
        setDebris(data.debris);
        setStatus("ready");
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(describeError(err));
        setStatus("error");
      })
      .finally(() => clearTimeout(wakingTimer));

    return () => {
      controller.abort();
      clearTimeout(wakingTimer);
    };
  }, [attempt]);

  const retry = useCallback(() => {
    setStatus("loading");
    setError(null);
    setAttempt((a) => a + 1);
  }, []);

  return { debris, status, error, retry };
}
