import { crc32, deflateSync } from "node:zlib";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { decodeScientificPng } from "./scientificPng";
import { loadSimulationRaster, useSimulationField } from "./SimulationField";

const eventId = "usp0007jcu";

// The Node test environment has no Canvas API. Capture the real rendered pixel
// bytes at the putImageData boundary instead of mocking the threshold logic.
function chunk(type: string, body: Uint8Array) {
  const data = Buffer.alloc(body.length + 12);
  data.writeUInt32BE(body.length);
  data.write(type, 4);
  data.set(body, 8);
  data.writeUInt32BE(crc32(data.subarray(4, -4)), data.length - 4);
  return data;
}

function png(width: number, height: number, colorType: number, rows: Uint8Array, extra = Buffer.alloc(0)) {
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width);
  header.writeUInt32BE(height, 4);
  header.set([8, colorType], 8);
  const compressed = deflateSync(rows);
  const mid = Math.floor(compressed.length / 2);
  return Uint8Array.from(Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", header), extra,
    chunk("IDAT", compressed.subarray(0, mid)), chunk("IDAT", compressed.subarray(mid)),
    chunk("IEND", new Uint8Array()),
  ])).buffer;
}

function browserPixels(values: number[][], size = { width: 1720, height: 850 }, bounds = false) {
  const { width, height } = size;
  const colorType = values.some(cell => cell[3] !== 255) ? 6
    : bounds || values.some(([r, g, b]) => r !== g || g !== b) ? 2 : 0;
  const channels = colorType === 6 ? 4 : colorType === 2 ? 3 : 1;
  const stride = width * channels + 1;
  const rows = new Uint8Array(stride * height).fill(255);
  for (let i = 0; i < rows.length; i += stride) {
    rows[i] = 0;
    if (bounds) for (let b = i + 3; b < i + stride; b += channels) rows[b] = 0;
  }
  values.forEach((cell, index) => rows.set(cell.slice(0, channels), 1 + index * channels));
  const fetchPNG = vi.fn(async () => new Response(png(width, height, colorType, rows),
    { headers: { "content-type": "image/png" } }));
  vi.stubGlobal("fetch", fetchPNG);
  vi.stubGlobal("createImageBitmap", async () => ({ ...size, close: () => {} }));
  let rendered: Uint8ClampedArray<ArrayBuffer>;
  vi.stubGlobal("document", { createElement: () => ({
    getContext: () => ({
      drawImage: () => {},
      // Simulate a browser returning modified source pixels.
      getImageData: () => ({ data: new Uint8ClampedArray(width * height * 4).fill(1) }),
      createImageData: () => ({ data: new Uint8ClampedArray(width * height * 4) }),
      putImageData: ({ data }: ImageData) => { rendered = data.slice(0, values.length * 4); },
    }),
    toBlob: (write: BlobCallback) => write(new Blob([rendered])),
  }) });
  return { fetchPNG };
}

const gray = (value: number) => [value, value, value, 255];
const pixels = async (blob: Blob) => Array.from(new Uint8Array(await blob.arrayBuffer()));

afterEach(() => vi.unstubAllGlobals());

describe("scientific PNG samples", () => {
  it("reconstructs every filter with RGB byte stride and wrapping addition", async () => {
    const encoded = png(2, 5, 2, Uint8Array.of(
      0, 2, 3, 4, 240, 250, 255,
      1, 10, 20, 30, 249, 2, 170,
      2, 70, 0, 255, 97, 235, 10,
      3, 41, 11, 26, 10, 9, 75,
      4, 190, 29, 217, 105, 10, 58,
    ));
    expect(await decodeScientificPng(encoded, 2, 5, 3)).toEqual(Uint8Array.of(
      2, 3, 4, 240, 250, 255,
      10, 20, 30, 3, 22, 200,
      80, 20, 29, 100, 1, 210,
      81, 21, 40, 100, 20, 200,
      15, 50, 1, 120, 60, 2,
    ));
  });

  it.each([[0], [0, 1, 2]])("rejects scanline length that does not match its header (%j)", async (...row) => {
    await expect(decodeScientificPng(png(1, 1, 0, Uint8Array.from(row)), 1, 1, 1))
      .rejects.toThrow("Invalid simulation PNG data length");
  });

  it("rejects an invalid scanline filter", async () => {
    await expect(decodeScientificPng(png(1, 1, 0, Uint8Array.of(5, 1)), 1, 1, 1))
      .rejects.toThrow("Invalid simulation PNG filter");
  });

  it("rejects transparency defined outside the grayscale samples", async () => {
    const transparent = chunk("tRNS", Uint8Array.of(0, 1));
    await expect(decodeScientificPng(png(1, 1, 0, Uint8Array.of(0, 1), transparent), 1, 1, 1))
      .rejects.toThrow("Unsupported simulation PNG chunk");
  });

  it("rejects a truncated chunk", async () => {
    const encoded = png(1, 1, 0, Uint8Array.of(0, 1)).slice(0, -1);
    await expect(decodeScientificPng(encoded, 1, 1, 1)).rejects.toThrow("Incomplete simulation PNG");
  });

  it("cancels an in-flight decode before publishing samples", async () => {
    const controller = new AbortController();
    const pending = decodeScientificPng(png(1, 1, 0, Uint8Array.of(0, 1)), 1, 1, 1, controller.signal);
    controller.abort();
    await expect(pending).rejects.toMatchObject({ name: "AbortError" });
  });
});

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

  it("paints exact PNG thresholds even when canvas changes the source pixels", async () => {
    const { fetchPNG } = browserPixels([0, 5, 6, 10, 11, 255].map(gray));
    const signal = new AbortController().signal;
    const raster = await loadSimulationRaster(eventId, signal);
    expect(fetchPNG).toHaveBeenCalledExactlyOnceWith("/__local-simulations/usp0007jcu.png", { signal, redirect: "error" });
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
    browserPixels([cell], size);
    await expect(loadSimulationRaster(eventId, new AbortController().signal)).rejects.toThrow();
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
