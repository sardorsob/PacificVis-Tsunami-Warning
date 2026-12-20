import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { loadSimulationRaster, useSimulationField } from "./SimulationField";

const eventId = "usp0007jcu";

// The Node test environment has no Canvas API. Capture the real rendered pixel
// bytes at the putImageData boundary instead of mocking the threshold logic.
function browserPixels(values: number[][], size = { width: 1720, height: 850 }, bounds = false) {
  const input = new Uint8ClampedArray(1720 * 850 * 4).fill(255);
  if (bounds)
    for (let i = 2; i < input.length; i += 4) input[i] = 0;
  values.forEach((rgba, index) => input.set(rgba, index * 4));
  const bitmap = { ...size, close: vi.fn() };
  const fetchPNG = vi.fn(async () => new Response(new Blob(["png"], { type: "image/png" })));
  vi.stubGlobal("fetch", fetchPNG);
  vi.stubGlobal("createImageBitmap", async () => bitmap);
  let rendered: Uint8ClampedArray<ArrayBuffer>;
  vi.stubGlobal("document", { createElement: () => ({
    getContext: () => ({
      drawImage: () => {},
      getImageData: () => ({ data: input }),
      createImageData: () => ({ data: new Uint8ClampedArray(input.length) }),
      putImageData: ({ data }: ImageData) => { rendered = data.slice(0, values.length * 4); },
    }),
    toBlob: (write: BlobCallback) => write(new Blob([rendered])),
  }) });
  return { fetchPNG, bitmap };
}

const gray = (value: number) => [value, value, value, 255];
const pixels = async (blob: Blob) => Array.from(new Uint8Array(await blob.arrayBuffer()));

afterEach(() => vi.unstubAllGlobals());

describe("local simulation raster", () => {
  it("waits for both travel grids and never reaches the overflow step", async () => {
    vi.stubGlobal("__LOCAL_TRAVEL_IDS__", ["usp000d3ka"]);
    browserPixels([[3, 4, 0, 255], [255, 255, 0, 255], [181, 181, 0, 255]], undefined, true);
    const raster = await loadSimulationRaster("usp000d3ka", new AbortController().signal);
    expect(raster.max).toBe(180);
    expect((await pixels(await raster.paint(3))).slice(0, 4)).toEqual([255, 202, 102, 255]);
    expect((await pixels(await raster.paint(2))).slice(0, 4)).toEqual([0, 0, 0, 0]);
    expect((await pixels(await raster.paint(4))).slice(0, 4)).toEqual([182, 244, 255, 255]);
    const end = await pixels(await raster.paint(180));
    expect(end.slice(0, 8)).toEqual([36, 151, 227, 255, 161, 167, 174, 255]);
    expect(end.slice(8)).toEqual([0, 0, 0, 0]);
  });

  it("preserves disagreement through the last frame and rejects reversed bounds", async () => {
    vi.stubGlobal("__LOCAL_TRAVEL_IDS__", ["usp000d3ka"]);
    browserPixels([[180, 181, 0, 255]], undefined, true);
    const signal = new AbortController().signal;
    const raster = await loadSimulationRaster("usp000d3ka", signal);
    expect(await pixels(await raster.paint(180))).toEqual([255, 202, 102, 255]);
    browserPixels([[180, 179, 0, 255]], undefined, true);
    await expect(loadSimulationRaster("usp000d3ka", signal)).rejects.toThrow("Invalid simulation pixel");
  });
  it("draws a valid blank frame at zero when the first available level is later", async () => {
    browserPixels([gray(2), gray(255)]);
    const raster = await loadSimulationRaster(eventId, new AbortController().signal);
    expect(await pixels(await raster.paint(0))).toEqual([0, 0, 0, 0, 0, 0, 0, 0]);
    expect(await pixels(await raster.paint(2))).toEqual([182, 244, 255, 255, 0, 0, 0, 0]);
  });

  it("paints integer thresholds without treating missing data or level zero as one another", async () => {
    const { fetchPNG, bitmap } = browserPixels([0, 5, 6, 10, 11, 255].map(gray));
    const signal = new AbortController().signal;
    const raster = await loadSimulationRaster(eventId, signal);
    expect(fetchPNG).toHaveBeenCalledExactlyOnceWith("/__local-simulations/usp0007jcu.png", { signal, redirect: "error" });
    expect(bitmap.close).toHaveBeenCalledOnce();
    expect(raster.max).toBe(11);
    expect(await pixels(await raster.paint(10.9))).toEqual([
      36, 141, 218, 255, 36, 141, 218, 255, 182, 244, 255, 255, 182, 244, 255, 255,
      0, 0, 0, 0, 0, 0, 0, 0,
    ]);
    expect(await pixels(await raster.paint(0))).toEqual([
      182, 244, 255, 255, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    ]);
  });

  it.each(["../usp0007jcu", "usp0007jcu?", "usp0007jcu\n", ""])("does not request an invalid ID %j", async id => {
    const { fetchPNG } = browserPixels([gray(0)]);
    await expect(loadSimulationRaster(id, new AbortController().signal)).rejects.toThrow();
    expect(fetchPNG).not.toHaveBeenCalled();
  });

  it.each([
    { cell: gray(251), size: { width: 1720, height: 850 } },
    { cell: [2, 1, 2, 255], size: { width: 1720, height: 850 } },
    { cell: [2, 2, 2, 0], size: { width: 1720, height: 850 } },
    { cell: gray(0), size: { width: 850, height: 1720 } },
    { cell: gray(255), size: { width: 1720, height: 850 } },
  ])("rejects an invalid or empty raster ($cell, $size)", async ({ cell, size }) => {
    const { bitmap } = browserPixels([cell], size);
    await expect(loadSimulationRaster(eventId, new AbortController().signal)).rejects.toThrow();
    expect(bitmap.close).toHaveBeenCalledOnce();
  });

  it("is idle with no event selected", () => {
    const { fetchPNG } = browserPixels([gray(0)]);
    function Example() {
      const field = useSimulationField(null, 0);
      return <svg data-status={field.status} data-max={field.max}>{field.image}</svg>;
    }
    expect(renderToStaticMarkup(<Example/>)).toBe('<svg data-status="idle" data-max="0"></svg>');
    expect(fetchPNG).not.toHaveBeenCalled();
  });
});
