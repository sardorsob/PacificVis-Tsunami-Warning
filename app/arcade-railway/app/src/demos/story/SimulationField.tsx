import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { type GridPair, availableGridPair, loadPair, HEIGHT, WIDTH, LEFT, TOP, PIXEL_M } from "./gridPair";

const UNAVAILABLE = 255;
export const calculatedTravel = (id: string) => availableGridPair(id);
const clampLevel = (level: number, max: number) => Math.min(max, Math.max(0, Math.floor(Number.isFinite(level) ? level : 0)));

export async function loadSimulationRaster(eventId: string, signal: AbortSignal) {
  const pair = await loadPair(eventId, availableGridPair(eventId, "point") ? "point" : "product", signal);
  const max = 180;
  const levels = new Uint8Array(WIDTH * HEIGHT);
  const earlier = new Uint8Array(levels.length);
  // A whole-second ceiling preserves the first 10-minute tick reaching each estimate.
  for (let i = 0; i < levels.length; i++) {
    if (pair.mask[i]) {
      earlier[i] = levels[i] = UNAVAILABLE;
      continue;
    }
    earlier[i] = Math.ceil(Math.min(pair.a[i], pair.b[i]) / 600);
    levels[i] = Math.ceil(Math.max(pair.a[i], pair.b[i]) / 600);
  }

  const canvas = document.createElement("canvas");
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Simulation canvas unavailable");
  const frame = context.createImageData(WIDTH, HEIGHT);
  const pixels = new Uint32Array(frame.data.buffer);
  const [latest] = new Uint32Array(Uint8Array.of(182, 244, 255, 255).buffer);
  const palette = new Uint32Array(256);
  const [held, between, both] = new Uint32Array(Uint8Array.of(
    161, 167, 174, 255, 255, 202, 102, 255, 36, 151, 227, 255,
  ).buffer);
  return { pair, max, async paint(level: number) {
    const limit = clampLevel(level, max);
    const front = Math.max(0, limit - 4);
    palette.fill(0);
    palette.fill(both, 0, front);
    palette.fill(latest, front, limit + 1);
    palette[UNAVAILABLE] = held;
    for (let i = 0; i < levels.length; i++)
      pixels[i] = earlier[i] <= limit && limit < levels[i] ? between : palette[levels[i]];
    context.putImageData(frame, 0, 0);
    return await new Promise<Blob>((resolve, reject) => {
      canvas.toBlob(result => result ? resolve(result) : reject(new Error("Simulation frame unavailable")), "image/png");
    });
  } };
}

type Request = { eventId: string; attempt: number };
type Result = { request: Request; blob: Blob; pair:GridPair; max: number; level: number } | { request: Request; blob: null };
type SimulationField = { pair:GridPair|null; image: ReactNode; status: "idle" | "loading" | "ready" | "error";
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
            setResult({ request, blob, pair:raster.pair, max: raster.max, level: drawing });
          } else schedule(target);
        }, fail);
      };
      scheduleRef.current = schedule;
      schedule(levelRef.current);
    }, fail);
    return () => { controller.abort(); scheduleRef.current = null; };
  }, [request]);

  const blob = current?.blob;
  const displayedLevel = current?.blob ? current.level : null;
  const attach = useCallback((node: SVGImageElement | null) => {
    if (!node || !blob) return;
    const url = URL.createObjectURL(blob);
    node.setAttribute("href", url);
    return () => URL.revokeObjectURL(url);
  }, [blob]);
  // Keep the image in native cells: metre-sized SVG images can be clipped in a magnified <use>.
  // WebKit can retain the previous raster in SVG use instances when only href changes.
  const image = useMemo(() => blob ? <image key={displayedLevel} ref={attach} transform={`scale(${PIXEL_M})`} x={LEFT / PIXEL_M} y={TOP / PIXEL_M} width={WIDTH} height={HEIGHT}
    aria-hidden="true" pointerEvents="none" style={{ imageRendering: "pixelated" }}/> : null, [blob, attach, displayedLevel]);
  return {
    pair:current?.blob?current.pair:null, image, status: request === null ? "idle" : current === null ? "loading" : current.blob ? "ready" : "error",
    max: current?.blob ? current.max : 0,
    displayedLevel,
    retry: () => { if (current?.blob === null) setAttempt(value => value === request?.attempt ? value + 1 : value); },
  };
}
