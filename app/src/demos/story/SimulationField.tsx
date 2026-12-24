import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { decodeScientificPng } from "./scientificPng";

const WIDTH = 1720, HEIGHT = 850;
const UNAVAILABLE = 255, LAST_LEVEL = 250;
declare const __LOCAL_TRAVEL_IDS__: string[];
export const calculatedTravel = (id: string) => import.meta.env.DEV
  && typeof __LOCAL_TRAVEL_IDS__ !== "undefined" && __LOCAL_TRAVEL_IDS__.includes(id);
const clampLevel = (level: number, max: number) => Math.min(max, Math.max(0, Math.floor(Number.isFinite(level) ? level : 0)));

export async function loadSimulationRaster(eventId: string, signal: AbortSignal) {
  if (!eventId || eventId.length > 64 || /[^a-z0-9_]/.test(eventId)) throw new Error("Invalid simulation event ID");
  const response = await fetch(`/__local-simulations/${eventId}.png`, { signal, redirect: "error" });
  if (!response.ok || response.headers.get("content-type") !== "image/png") throw new Error("Simulation PNG unavailable");
  const travel = calculatedTravel(eventId);
  const channels = travel ? 3 : 1;
  const samples = await decodeScientificPng(await response.arrayBuffer(), WIDTH, HEIGHT, channels, signal);
  signal.throwIfAborted();
  const levels = travel ? new Uint8Array(WIDTH * HEIGHT) : samples;
  const earlier = travel ? new Uint8Array(levels.length) : null;
  let max = -1;
  for (let i = 0, pixel = 0; i < levels.length; i++, pixel += channels) {
    const first = samples[pixel], level = samples[pixel + (travel ? 1 : 0)];
    // Travel PNG: two ordered 10-minute thresholds; 181 beyond 30h, 255 unavailable.
    const invalid = travel
      ? samples[pixel + 2] !== 0 || (level === UNAVAILABLE ? first !== UNAVAILABLE : first > level || level > 181)
      : level > LAST_LEVEL && level !== UNAVAILABLE;
    if (invalid) throw new Error("Invalid simulation pixel");
    if (earlier) { levels[i] = level; earlier[i] = first; }
    if (level !== UNAVAILABLE && level > max) max = level;
  }
  if (max < 0) throw new Error("Simulation has no data");
  if (travel) max = 180;

  const canvas = document.createElement("canvas");
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Simulation canvas unavailable");
  const frame = context.createImageData(WIDTH, HEIGHT);
  const pixels = new Uint32Array(frame.data.buffer);
  const [reached, latest] = new Uint32Array(Uint8Array.of(36, 141, 218, 255, 182, 244, 255, 255).buffer);
  const palette = new Uint32Array(256);
  const [held, between, both] = new Uint32Array(Uint8Array.of(
    161, 167, 174, 255, 255, 202, 102, 255, 36, 151, 227, 255,
  ).buffer);
  return { max, async paint(level: number) {
    const limit = clampLevel(level, max);
    const front = Math.max(0, limit - 4);
    palette.fill(0);
    palette.fill(earlier ? both : reached, 0, front);
    palette.fill(latest, front, limit + 1);
    if (earlier) palette[UNAVAILABLE] = held;
    for (let i = 0; i < levels.length; i++)
      pixels[i] = earlier && earlier[i] <= limit && limit < levels[i] ? between : palette[levels[i]];
    context.putImageData(frame, 0, 0);
    return await new Promise<Blob>((resolve, reject) => {
      canvas.toBlob(result => result ? resolve(result) : reject(new Error("Simulation frame unavailable")), "image/png");
    });
  } };
}

type Request = { eventId: string; attempt: number };
type Result = { request: Request; blob: Blob; max: number; level: number } | { request: Request; blob: null };
type SimulationField = { image: ReactNode; status: "idle" | "loading" | "ready" | "error";
  max: number; displayedLevel: number | null; retry: () => void };

export function useSimulationField(eventId: string | null, level: number): SimulationField {
  const [attempt, setAttempt] = useState(0);
  const request = useMemo(() => eventId === null ? null : { eventId, attempt }, [eventId, attempt]);
  const [result, setResult] = useState<Result | null>(null);
  const current = result?.request === request ? result : null;
  const levelRef = useRef(level);
  const scheduleRef = useRef<((level: number) => void) | null>(null);

  useEffect(() => {
    levelRef.current = level;
    scheduleRef.current?.(level);
  }, [level]);

  useEffect(() => {
    setResult(null);
    if (!request) return;
    const controller = new AbortController();
    const fail = () => {
      if (!controller.signal.aborted) {
        scheduleRef.current = null;
        setResult({ request, blob: null });
      }
    };
    void loadSimulationRaster(request.eventId, controller.signal).then(raster => {
      if (controller.signal.aborted) return;
      let target = 0, last = -1, busy = false;
      const schedule = (next: number) => {
        target = clampLevel(next, raster.max);
        if (busy || last === target) return;
        busy = true;
        const drawing = target;
        void raster.paint(drawing).then(blob => {
          if (controller.signal.aborted) return;
          busy = false;
          if (drawing === target) {
            last = drawing;
            setResult({ request, blob, max: raster.max, level: drawing });
          } else schedule(target);
        }, fail);
      };
      scheduleRef.current = schedule;
      schedule(levelRef.current);
    }, fail);
    return () => { controller.abort(); scheduleRef.current = null; };
  }, [request]);

  const blob = current?.blob;
  const attach = useCallback((node: SVGImageElement | null) => {
    if (!node || !blob) return;
    const url = URL.createObjectURL(blob);
    node.setAttribute("href", url);
    return () => URL.revokeObjectURL(url);
  }, [blob]);
  // Keep the image in native cells: metre-sized SVG images can be clipped in a magnified <use>.
  const image = useMemo(() => blob ? <image ref={attach} transform="scale(20000)" x={-WIDTH / 2} y={-HEIGHT / 2} width={WIDTH} height={HEIGHT}
    aria-hidden="true" pointerEvents="none" style={{ imageRendering: "pixelated" }}/> : null, [blob, attach]);
  return {
    image, status: request === null ? "idle" : current === null ? "loading" : current.blob ? "ready" : "error",
    max: current?.blob ? current.max : 0,
    displayedLevel: current?.blob ? current.level : null,
    retry: () => { if (current?.blob === null) setAttempt(value => value === request?.attempt ? value + 1 : value); },
  };
}
