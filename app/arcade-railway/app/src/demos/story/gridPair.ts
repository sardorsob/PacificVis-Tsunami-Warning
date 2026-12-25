import { bytes, events } from "../publicData";

export type PairKind = "scale" | "product" | "source" | "bathymetry" | "coastal" | "fine" | "point";

const native = { button: "ETOPO 2′", name: "ETOPO2v2c 2′" };
const coarsened = { button: "ETOPO 6′", name: "Coarsened ETOPO2v2c 6′" };
const gebco = { button: "GEBCO 6′", name: "GEBCO 2025 6′" };
export const GRID_LABELS = {
  scale: { label: "Resolution", a: native, b: coarsened },
  product: { label: "Grid products", a: native, b: gebco },
  source: {
    label: "Starting cell",
    a: { button: "Reference start", name: "Reference start" },
    b: { button: "North start", name: "North start" },
  },
  bathymetry: { label: "Bathymetry at 6′", a: coarsened, b: gebco },
  coastal: { label: "Coastal 4′", a: native, b: { button: "ETOPO 4′", name: "Coarsened ETOPO2v2c 4′" } },
  point: { label: "Point source 2′", a: native, b: { button: "GEBCO 2′", name: "Filtered GEBCO 2025 2′" } },
  fine: { label: "Fine grids 2′", a: native, b: { button: "GEBCO 2′", name: "Filtered GEBCO 2025 2′" } },
} as const;

export function gapCheck(pair: PairKind) {
  if (pair === "point") return "the 2′ pair or an available native check";
  return pair === "bathymetry" || pair === "coastal" || pair === "fine"
    ? "this pair or the native ETOPO 2′ vs GEBCO 6′ check" : "this pair or the ETOPO–GEBCO check";
}

export type GridPair = {
  eventId: string;
  pair: PairKind;
  width: number;
  height: number;
  mask: Uint8Array;
  a: Uint32Array;
  b: Uint32Array;
};

export type CellReading =
  | { state: "withheld"; reason: string }
  | { state: "valid"; aSeconds: number; bSeconds: number;
      band: number; direction: "equal" | "earlier" | "later"; underMinute: boolean };

export const WIDTH = 860, HEIGHT = 425;
// Even rows and columns retain the centres of the original 20 km pixels.
export const PIXEL_M = 40_000, LEFT = -17_210_000, TOP = -8_510_000;
const COUNT = WIDTH * HEIGHT;
const REASONS = ["", "Grid land", "Outside projection", "No common data", "Mixed or coastal cell",
  "Disconnected water", "Beyond 30 hours", "More than 60 minutes apart"];

const POINT_SCOPES: Readonly<Record<string, string>> = {
  official20010623203314130_33: "Atico · 2001-06-23 20:33:14.130 UTC. Distributed rupture omitted. Dry 6′ source prevents the native timing check.",
  usp000gs2d: "Manokwari · 2009-01-03 19:43:50.650 UTC. First shock only. Dry 6′ source prevents the native timing check.",
  usp000h2g9: "Sola · 2009-10-07 22:03:14.470 UTC. First shock only. The stronger later shock is excluded.",
  usp0008rpa: "Aitape · 1998-07-17 08:49:13.280 UTC. Earthquake only. Delayed slump omitted. Local timing remains unknown.",
};

export function availableGridPair(eventId: string, pair?: PairKind) {
  const event = events.find(e => e.id === eventId);
  return !!event && event.family !== "depth" && event.modes.includes(pair ?? (event.family === "point" ? "point" : "product"));
}

export function fineExtension(eventId: string) {
  return availableGridPair(eventId, "fine") && availableGridPair(eventId, "scale");
}

export function pointScope(eventId: string) {
  return availableGridPair(eventId, "point") ? POINT_SCOPES[eventId] : undefined;
}

export function componentClock(eventId: string) {
  const event = events.find(e => e.id === eventId && e.family === "component");
  return event && `${event.label} · ${event.utc.replace("T", " ").replace("Z", " UTC")}`;
}

export function independentGridComparison(eventId: string) {
  return events.some(e => e.id === eventId && e.family !== "depth" && !e.legacy);
}

// The sealed export stores each delta's four little-endian bytes in separate planes.
// Unsigned addition wraps when a row or a masked pixel resets the elapsed time.
function decodeTimes(data: Uint8Array, start: number) {
  const times = new Uint32Array(COUNT);
  let elapsed = 0;
  for (let i = 0; i < COUNT; i++) {
    const j = start + i;
    const delta = data[j] | data[j + COUNT] << 8 | data[j + 2 * COUNT] << 16 | data[j + 3 * COUNT] << 24;
    elapsed = (elapsed + delta) >>> 0;
    times[i] = elapsed;
  }
  return times;
}

export async function loadPair(eventId: string, pair: PairKind, signal: AbortSignal): Promise<GridPair> {
  if (!availableGridPair(eventId, pair)) throw new Error("Grid pair unavailable");
  const raw = new Uint8Array(await bytes(`${eventId}.${pair}.bin`, signal));
  signal.throwIfAborted();
  if (raw.length !== 9 * COUNT) throw new Error("Invalid grid pair length");
  const mask = raw.slice(0, COUNT);
  const a = decodeTimes(raw, COUNT), b = decodeTimes(raw, COUNT * 5);
  for (let i = 0; i < COUNT; i++) {
    if (mask[i] >= REASONS.length || (mask[i] ? a[i] !== 0 || b[i] !== 0
      : a[i] > 108000 || b[i] > 108000 || Math.abs(b[i] - a[i]) > 3600))
      throw new Error("Invalid grid cell");
  }
  return { eventId, pair, width: WIDTH, height: HEIGHT, mask, a, b };
}

// All public comparisons use the difference of the two separately rounded seconds.
export function gapBand(seconds: number) {
  return seconds < 300 ? 0 : seconds < 900 ? 1 : seconds < 1800 ? 2 : 3;
}

export function readCell(pair: GridPair, index: number): CellReading {
  if (!Number.isInteger(index) || index < 0 || index >= pair.width * pair.height)
    return { state: "withheld", reason: REASONS[2] };
  const state = pair.mask[index];
  if (state !== 0) return { state: "withheld", reason: state === 7 && pair.pair !== "product"
    ? `Gap over 60 minutes in ${gapCheck(pair.pair)}` : REASONS[state] };
  const aSeconds = pair.a[index], bSeconds = pair.b[index], delta = bSeconds - aSeconds;
  return {
    state: "valid", aSeconds, bSeconds, band: gapBand(Math.abs(delta)),
    direction: delta === 0 ? "equal" : delta < 0 ? "earlier" : "later", underMinute: Math.abs(delta) < 60,
  };
}
