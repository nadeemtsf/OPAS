/// <reference lib="webworker" />
/**
 * Propagates the whole catalogue off the main thread so the globe stays
 * smooth. The main thread sends one request at a time and only ever asks for
 * the latest simulation time, so slow devices simply update less often.
 */
import type { SatRec } from "satellite.js";
import { buildSatrecs, propagateAll, type ElementRow } from "../utils/propagation";

export type WorkerRequest =
  | { type: "init"; order: number[]; elements: ElementRow[] }
  | { type: "propagate"; time: number };

export type WorkerResponse =
  | { type: "ready"; propagatable: number }
  | { type: "positions"; time: number; positions: Float32Array };

const ctx = self as unknown as DedicatedWorkerGlobalScope;
let satrecs: (SatRec | null)[] = [];

ctx.onmessage = (event: MessageEvent<WorkerRequest>) => {
  const msg = event.data;
  if (msg.type === "init") {
    satrecs = buildSatrecs(msg.order, msg.elements);
    const reply: WorkerResponse = { type: "ready", propagatable: satrecs.filter(Boolean).length };
    ctx.postMessage(reply);
  } else {
    const positions = propagateAll(satrecs, msg.time);
    const reply: WorkerResponse = { type: "positions", time: msg.time, positions };
    ctx.postMessage(reply, [positions.buffer]);
  }
};
