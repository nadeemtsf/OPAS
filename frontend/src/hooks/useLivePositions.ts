import { useEffect, useRef, useState } from "react";
import { API_BASE } from "../constants";
import type { Debris } from "../types";
import { http } from "../utils/http";
import type { ElementRow } from "../utils/propagation";
import type { WorkerRequest, WorkerResponse } from "../workers/propagator.worker";

export interface LivePositions {
  /** Simulation time (Unix ms) the positions are valid for. */
  time: number;
  /** [lat°, lng°, alt km] per catalogue object, aligned with the debris array; NaN if unavailable. */
  positions: Float32Array;
}

/**
 * Propagate the whole catalogue to `timeMs` in a Web Worker.
 *
 * Positions arrive asynchronously; while the worker is busy, newer requested
 * times replace older ones, so the display tracks the clock as fast as the
 * device allows without queueing stale work. If elements can't be loaded the
 * hook returns null and the globe keeps the catalogue snapshot positions.
 */
export function useLivePositions(debris: Debris[], timeMs: number) {
  const [live, setLive] = useState<LivePositions | null>(null);
  const [ready, setReady] = useState(false);
  const busy = useRef(false);
  const wantedTime = useRef(timeMs);
  const sentTime = useRef<number | null>(null);
  const requestRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    if (debris.length === 0) return;
    const controller = new AbortController();
    const worker = new Worker(new URL("../workers/propagator.worker.ts", import.meta.url), { type: "module" });

    const request = () => {
      if (busy.current || sentTime.current === wantedTime.current) return;
      busy.current = true;
      sentTime.current = wantedTime.current;
      worker.postMessage({ type: "propagate", time: wantedTime.current } satisfies WorkerRequest);
    };

    worker.onmessage = (event: MessageEvent<WorkerResponse>) => {
      const msg = event.data;
      if (msg.type === "ready") {
        console.info("[OPAS] Live propagation ready", { objects: msg.propagatable });
        setReady(true);
      } else {
        setLive({ time: msg.time, positions: msg.positions });
      }
      busy.current = false;
      request();
    };
    worker.onerror = (error) => console.error("[OPAS] Propagation worker failed", error.message);

    http
      .get<{ count: number; elements: ElementRow[] }>(`${API_BASE}/debris/elements`, {
        signal: controller.signal,
        timeout: 90_000,
      })
      .then(({ data }) => {
        busy.current = true;
        worker.postMessage({
          type: "init",
          order: debris.map((d) => d.norad_id),
          elements: data.elements,
        } satisfies WorkerRequest);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          console.warn("[OPAS] Live propagation unavailable; showing catalogue snapshot", error);
        }
      });

    // Expose the request function to the time effect below.
    requestRef.current = request;
    return () => {
      controller.abort();
      worker.terminate();
      requestRef.current = null;
      busy.current = false;
      sentTime.current = null;
      setReady(false);
      setLive(null);
    };
  }, [debris]);

  useEffect(() => {
    wantedTime.current = timeMs;
    if (ready) requestRef.current?.();
  }, [timeMs, ready]);

  return live;
}
