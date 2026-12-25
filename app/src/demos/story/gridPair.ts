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
  data: DataView;
};

export type CellReading =
  | { state: "withheld"; reason: string }
  | { state: "valid"; aSeconds: number; bSeconds: number; aDepthM: number; bDepthM: number;
      band: number; direction: "equal" | "earlier" | "later"; underMinute: boolean };

export const CELL_STRIDE = 14;
const WIDTH = 1720, HEIGHT = 850, BYTE_LENGTH = WIDTH * HEIGHT * CELL_STRIDE;
declare const __LOCAL_GRID_PAIRS__: readonly { eventId: string; pair: PairKind; sha256: string; independent?: true; alternative?: "coast" | "component" | "fine" | "point" }[];
const REASONS = ["", "Land", "Outside the grid", "Missing input", "Mixed or coastal cell",
  "Disconnected", "Beyond 30 hours", "More than 60 minutes apart"];
const BAND_EDGES = [0, 300, 900, 1800, 3600];

// Only these two reviewed USGS origins have a component-specific clock.
const COMPONENT_CLOCKS: Readonly<Record<string, string>> = {
  usp0007jcu: "Adak Mw 7.9 · 1996-06-10 04:03:35.480 UTC",
  usp000h5np: "Gizo Mw 7.1 · 2010-01-03 22:36:25.640 UTC",
};

// The 4′ block is mixed at Lakatoro too, so only the 2′ alternative is possible there.
const WET_FOUR = new Set(["usp000bbpf", "official20100227063411530_30"]);

const POINT_SCOPES: Readonly<Record<string, string>> = {
  official20010623203314130_33: "Atico · 2001-06-23 20:33:14.130 UTC. Distributed rupture omitted. Dry 6′ source prevents the native timing check.",
  usp000gs2d: "Manokwari · 2009-01-03 19:43:50.650 UTC. First shock only. Dry 6′ source prevents the native timing check.",
  usp000h2g9: "Sola · 2009-10-07 22:03:14.470 UTC. First shock only. The stronger later shock is excluded.",
  usp0008rpa: "Aitape · 1998-07-17 08:49:13.280 UTC. Earthquake only. Delayed slump omitted. Local timing remains unknown.",
};

function entriesFor(eventId: string) {
  if (!import.meta.env.DEV || typeof __LOCAL_GRID_PAIRS__ === "undefined") return [];
  return __LOCAL_GRID_PAIRS__.filter(entry => {
    if (entry.eventId !== eventId) return false;
    if (Object.hasOwn(POINT_SCOPES, eventId) || entry.pair === "point" || entry.alternative === "point")
      return Object.hasOwn(POINT_SCOPES, eventId) && entry.pair === "point"
        && entry.alternative === "point" && entry.independent === true;
    const coastal = entry.pair === "coastal" || entry.pair === "fine";
    if (Object.hasOwn(COMPONENT_CLOCKS, eventId))
      return !coastal && entry.alternative === "component" && entry.independent === true;
    if (entry.alternative === "fine")
      return entry.pair === "fine" && !WET_FOUR.has(eventId) && eventId !== "usp0009j4n";
    if (coastal) {
      const supported = WET_FOUR.has(eventId) || (eventId === "usp0009j4n" && entry.pair === "fine");
      return supported && entry.alternative === "coast" && entry.independent === true;
    }
    return entry.alternative === undefined;
  });
}

function approved(id: string, pair: PairKind) {
  return entriesFor(id).find(entry => entry.pair === pair);
}

export function availableGridPair(eventId: string, pair?: PairKind) {
  return pair ? !!approved(eventId, pair) : entriesFor(eventId).length > 0;
}

export function fineExtension(eventId: string) {
  return approved(eventId, "fine")?.alternative === "fine";
}

export function pointScope(eventId: string) {
  return approved(eventId, "point") ? POINT_SCOPES[eventId] : undefined;
}

export function componentClock(eventId: string) {
  return entriesFor(eventId).some(entry => entry.alternative === "component") ? COMPONENT_CLOCKS[eventId] : undefined;
}

export function independentGridComparison(eventId: string) {
  return entriesFor(eventId).some(entry => entry.independent === true);
}

export async function loadPair(eventId: string, pair: PairKind, signal: AbortSignal): Promise<GridPair> {
  signal.throwIfAborted();
  const entry = approved(eventId, pair);
  if (!entry) throw new Error("Grid pair unavailable");
  const prefix = entry.alternative ? "/__local-grid-alternatives/" : "/__local-grid-pairs/";
  const response = await fetch(`${prefix}${eventId}.${pair}.bin`,
    { signal, redirect: "error", cache: "no-store", mode: "same-origin" });
  signal.throwIfAborted();
  if (response.status !== 200 || response.redirected
      || response.headers.get("content-type") !== "application/octet-stream"
      || response.headers.get("content-length") !== String(BYTE_LENGTH)) {
    await response.body?.cancel().catch(() => undefined);
    throw new Error("Invalid grid pair response");
  }
  const buffer = await response.arrayBuffer();
  signal.throwIfAborted();
  if (buffer.byteLength !== BYTE_LENGTH) throw new Error("Invalid grid pair length");
  const digest = await crypto.subtle.digest("SHA-256", buffer);
  signal.throwIfAborted();
  const hex = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, "0")).join("");
  if (hex !== entry.sha256) throw new Error("Invalid grid pair digest");
  const data = new DataView(buffer);
  for (let offset = 0; offset < BYTE_LENGTH; offset += CELL_STRIDE) checkedState(data, offset);
  return { eventId, pair, width: WIDTH, height: HEIGHT, data };
}

function checkedState(data: DataView, offset: number) {
  const state = data.getUint8(offset + 12);
  const flags = data.getUint8(offset + 13);
  const a = data.getUint32(offset, true), b = data.getUint32(offset + 4, true);
  if (state > 0 && state < REASONS.length && !flags && !a && !b && !data.getUint32(offset + 8))
    return state;
  if (state !== 0 || flags > 31 || a > 108000 || b > 108000
      || !data.getUint16(offset + 8, true) || !data.getUint16(offset + 10, true))
    throw new Error("Invalid grid cell");

  const band = flags & 3, direction = (flags >> 2) & 3, underMinute = !!(flags & 16);
  const difference = b - a, magnitude = Math.abs(difference);
  // Ceil can make a nonzero gap look tied or move it onto a boundary, but never past it.
  if (direction === 0 ? flags !== 0 || difference !== 0
    : direction === 3 || (a === 0 && b === 0) || (direction === 1 ? difference > 0 : difference < 0)
      || magnitude < BAND_EDGES[band] || magnitude > BAND_EDGES[band + 1]
      || (underMinute ? band !== 0 || magnitude > 60 : magnitude < 60))
    throw new Error("Invalid grid cell flags");
  return state;
}

export function readCell(pair: GridPair, index: number): CellReading {
  if (!Number.isInteger(index) || index < 0 || index >= pair.width * pair.height)
    return { state: "withheld", reason: REASONS[2] };
  const { data } = pair, offset = index * CELL_STRIDE;
  const state = checkedState(data, offset);
  if (state !== 0) return { state: "withheld", reason: state === 7 && pair.pair !== "product"
    ? `Gap over 60 minutes in ${gapCheck(pair.pair)}` : REASONS[state] };
  const flags = data.getUint8(offset + 13), direction = (flags >> 2) & 3;
  return {
    state: "valid", aSeconds: data.getUint32(offset, true), bSeconds: data.getUint32(offset + 4, true),
    aDepthM: data.getUint16(offset + 8, true), bDepthM: data.getUint16(offset + 10, true),
    band: flags & 3, direction: direction === 0 ? "equal" : direction === 1 ? "earlier" : "later",
    underMinute: !!(flags & 16),
  };
}
