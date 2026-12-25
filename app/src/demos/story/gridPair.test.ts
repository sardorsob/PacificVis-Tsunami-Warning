import { createHash } from "node:crypto";
import { afterEach, expect, test, vi } from "vitest";
import { availableGridPair, componentClock, loadPair, readCell, type GridPair } from "./gridPair";

function record(a: number, b: number, aDepth: number, bDepth: number, state: number, flags: number) {
  const data = new DataView(new ArrayBuffer(14));
  data.setUint32(0, a, true);
  data.setUint32(4, b, true);
  data.setUint16(8, aDepth, true);
  data.setUint16(10, bDepth, true);
  data.setUint8(12, state);
  data.setUint8(13, flags);
  return data;
}

function sample(data: DataView): GridPair {
  return { eventId: "us10006jbi", pair: "scale", width: 1, height: 1, data };
}

test("reads little-endian cells and preserves an earlier sub-minute gap through a rounded tie", () => {
  expect(readCell(sample(record(4097, 4097, 1250, 1200, 0, 0x14)), 0)).toEqual({
    state: "valid", aSeconds: 4097, bSeconds: 4097, aDepthM: 1250, bDepthM: 1200,
    band: 0, direction: "earlier", underMinute: true,
  });
});

test.each([
  [0, 0, 0], [60, 0x18, 0], [60, 0x08, 0],
  [300, 0x08, 0], [300, 0x09, 1], [900, 0x09, 1], [900, 0x0a, 2],
  [1800, 0x0a, 2], [1800, 0x0b, 3], [3600, 0x0b, 3],
])("reads the native flags when a rounded gap of %i s has flags %i", (gap, flags, band) => {
  expect(readCell(sample(record(1000, 1000 + gap, 100, 100, 0, flags)), 0)).toMatchObject({
    state: "valid", band, direction: flags ? "later" : "equal", underMinute: !!(flags & 16),
  });
});

test.each([
  [160, 160, 9, 0], [0, 1, 1, 0], [160, 160, 0, 0x20], [160, 160, 0, 0x0c],
  [160, 160, 0, 0x08], [160, 161, 0, 0x14], [160, 161, 0, 0],
  [0, 0, 0, 0x14], [0, 0, 0, 0x18],
  [160, 459, 0, 0x09], [160, 3761, 0, 0x0b], [160, 108001, 0, 0x0b],
])("refuses an impossible cell (%i s, %i s, state %i, flags %i)", (a, b, state, flags) => {
  expect(() => readCell(sample(record(a, b, state === 1 ? 0 : 10, state === 1 ? 0 : 10, state, flags)), 0))
    .toThrow("Invalid grid cell");
});

test("withheld cells and out-of-range indices never yield numeric fields", () => {
  const pair = sample(record(0, 0, 0, 0, 7, 0));
  expect(readCell(pair, 0)).toEqual({
    state: "withheld", reason: "Gap over 60 minutes in this pair or the ETOPO–GEBCO check",
  });
  expect(readCell({ ...pair, pair: "product" }, 0)).toEqual({
    state: "withheld", reason: "More than 60 minutes apart",
  });
  expect(readCell({ ...pair, pair: "bathymetry" }, 0)).toEqual({
    state: "withheld", reason: "Gap over 60 minutes in this pair or the native ETOPO 2′ vs GEBCO 6′ check",
  });
  for (const index of [-1, 1, 0.5, NaN]) {
    expect(readCell(pair, index)).toEqual({ state: "withheld", reason: "Outside the grid" });
  }
});

const id = "us10006jbi";
const byteLength = 20_468_000;
const headers = { "content-type": "application/octet-stream", "content-length": String(byteLength) };

function allowBoth(buffer: ArrayBuffer) {
  const sha256 = createHash("sha256").update(new Uint8Array(buffer)).digest("hex");
  vi.stubGlobal("__LOCAL_GRID_PAIRS__", [
    { eventId: id, pair: "scale", sha256 }, { eventId: id, pair: "product", sha256 },
  ]);
}

afterEach(() => vi.unstubAllGlobals());

test("loads only the selected approved pair on request, with byte-exact identity", async () => {
  const bytes = new ArrayBuffer(byteLength);
  const view = new DataView(bytes);
  for (let offset = 12; offset < byteLength; offset += 14) view.setUint8(offset, 1);
  new Uint8Array(bytes).set(new Uint8Array(record(1187, 1487, 2300, 2900, 0, 0x08).buffer));
  allowBoth(bytes);
  const fetch = vi.fn(async () => new Response(bytes, { headers }));
  vi.stubGlobal("fetch", fetch);
  expect(availableGridPair(id)).toBe(true);
  expect(fetch).not.toHaveBeenCalled();
  const { signal } = new AbortController();
  const pair = await loadPair(id, "product", signal);
  expect(fetch).toHaveBeenCalledWith("/__local-grid-pairs/us10006jbi.product.bin",
    expect.objectContaining({ redirect: "error", signal }));
  expect(pair).toMatchObject({ eventId: id, pair: "product", width: 1720, height: 850 });
  expect(readCell(pair, 0)).toMatchObject({ state: "valid", band: 0, direction: "later" });
  expect(readCell(pair, 1)).toEqual({ state: "withheld", reason: "Land" });
});

test("an unavailable event cannot trigger a fetch", async () => {
  allowBoth(new ArrayBuffer(0));
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  expect(availableGridPair("unreviewed")).toBe(false);
  await expect(loadPair("unreviewed", "scale", new AbortController().signal)).rejects.toThrow("unavailable");
  expect(fetch).not.toHaveBeenCalled();
});

test("rejects response metadata, redirects, short bodies, changed bytes, and checked but malformed cells", async () => {
  const signal = new AbortController().signal;
  const bytes = new ArrayBuffer(byteLength);
  allowBoth(bytes);
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  fetch.mockResolvedValueOnce(new Response(null, { status: 302 }));
  await expect(loadPair(id, "scale", signal)).rejects.toThrow("response");
  fetch.mockResolvedValueOnce(new Response(new ArrayBuffer(1), { headers }));
  await expect(loadPair(id, "scale", signal)).rejects.toThrow("length");
  const view = new DataView(bytes);
  view.setUint8(12, 1);
  fetch.mockResolvedValueOnce(new Response(bytes, { headers }));
  await expect(loadPair(id, "scale", signal)).rejects.toThrow("digest");
  allowBoth(bytes);
  fetch.mockResolvedValueOnce(new Response(bytes, { headers }));
  await expect(loadPair(id, "scale", signal)).rejects.toThrow("Invalid grid cell");
});

test("does not yield a pair when an old event's response body resolves after abort", async () => {
  const bytes = new ArrayBuffer(byteLength);
  allowBoth(bytes);
  const control = new AbortController();
  let resolve!: (bytes: ArrayBuffer) => void;
  let startReading!: () => void;
  const body = new Promise<ArrayBuffer>(done => { resolve = done; });
  const reading = new Promise<void>(done => { startReading = done; });
  vi.stubGlobal("fetch", async () => ({
    status: 200, redirected: false, headers: new Headers(headers),
    arrayBuffer: () => { startReading(); return body; },
  }));
  const pending = loadPair(id, "scale", control.signal);
  await reading;
  control.abort();
  resolve(bytes);
  await expect(pending).rejects.toMatchObject({ name: "AbortError" });
});

test("fails closed for untagged alternatives, other sequences and unexpected coastal events", () => {
  vi.stubGlobal("__LOCAL_GRID_PAIRS__", [
    { eventId: "usp0007jcu", pair: "product", independent: true },
    { eventId: "usp000h5np", pair: "product", alternative: "component" },
    { eventId: "usp000gs2d", pair: "product", alternative: "component", independent: true },
    { eventId: "usp000h2g9", pair: "fine", alternative: "coast", independent: true },
    { eventId: "usp000bbpf", pair: "coastal", independent: true },
    { eventId: "usp000bbpf", pair: "fine", alternative: "coast" },
    { eventId: "usp0009j4n", pair: "coastal", alternative: "coast", independent: true },
  ]);
  for (const eventId of ["usp0007jcu", "usp000h5np", "usp000gs2d", "usp000h2g9", "usp000bbpf", "usp0009j4n"]) {
    expect(availableGridPair(eventId)).toBe(false);
    expect(componentClock(eventId)).toBeUndefined();
  }
});

test.each([
  ["official20100227063411530_30", "coastal", "coast"],
  ["usp000bbpf", "fine", "coast"],
  ["usp0007jcu", "scale", "component"],
  ["usp000h5np", "product", "component"],
] as const)("fetches %s %s only from the separate local alternative route", async (eventId, pair, alternative) => {
  vi.stubGlobal("__LOCAL_GRID_PAIRS__", [{ eventId, pair, alternative, independent: true }]);
  const fetch = vi.fn(async () => new Response(null, { status: 404 }));
  vi.stubGlobal("fetch", fetch);
  const { signal } = new AbortController();
  await expect(loadPair(eventId, pair, signal)).rejects.toThrow("response");
  expect(fetch).toHaveBeenCalledExactlyOnceWith(`/__local-grid-alternatives/${eventId}.${pair}.bin`,
    expect.objectContaining({ mode: "same-origin", redirect: "error", signal }));
});
