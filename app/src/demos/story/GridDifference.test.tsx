import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { differencePixels, GridDifferenceKey } from "./GridDifference";
import { CELL_STRIDE, type GridPair } from "./gridPair";

const pair: GridPair = { eventId: "test", pair: "scale", width: 1, height: 1, data: new DataView(new ArrayBuffer(14)) };

it("names both calculated maps and explains the fixed, playback-independent minute key", () => {
  const scale = renderToStaticMarkup(<GridDifferenceKey pair={pair}/>);
  const product = renderToStaticMarkup(<GridDifferenceKey pair={{ ...pair, pair: "product" }}/>);
  const bathymetry = renderToStaticMarkup(<GridDifferenceKey pair={{ ...pair, pair: "bathymetry" }}/>);
  expect(bathymetry).toContain("Coarsened ETOPO2v2c 6′ and GEBCO 2025 6′");
  expect(bathymetry).toContain("native ETOPO 2′ vs GEBCO 6′ check");
  expect(bathymetry).not.toContain("ETOPO2v2c 2′");
  for (const key of [scale, product, bathymetry]) {
    expect(key).toContain("0–&lt;5");
    expect(key).toContain("5–&lt;15");
    expect(key).toContain("15–&lt;30");
    expect(key).toContain("30–60");
    expect(key).toContain("minutes");
    expect(key).toContain("Gray");
    expect(key).toContain("playback");
    expect(key).toContain("Two estimates, not observations");
  }
  expect(scale).toContain("ETOPO2v2c 2′ and coarsened ETOPO2v2c 6′");
  expect(product).toContain("ETOPO2v2c 2′ and GEBCO 2025 6′");
  expect(scale).toContain("gap over 60 min in this pair or the ETOPO–GEBCO check");
  expect(product).toContain("over 60 min apart");
  expect(product).not.toContain("or the ETOPO–GEBCO check");
});

it("paints the fixed bands from flags, including rounded edges and withheld cells", () => {
  // Seconds A, seconds B, state, flags. Equal and sub-minute differences
  // can round to identical seconds, and lower bands can round up to an edge.
  const cells = [
    [700, 700, 0, 0], [700, 700, 0, 24],
    [1000, 700, 0, 4], [700, 1000, 0, 9],
    [1600, 700, 0, 5], [700, 1600, 0, 10],
    [2500, 700, 0, 6], [700, 2500, 0, 11], [4300, 700, 0, 7],
    [0, 0, 1, 0], [0, 0, 2, 0], [0, 0, 3, 0], [0, 0, 4, 0],
    [0, 0, 5, 0], [0, 0, 6, 0], [0, 0, 7, 0],
  ];
  const data = new DataView(new ArrayBuffer(cells.length * CELL_STRIDE));
  cells.forEach(([a, b, state, flags], index) => {
    const offset = index * CELL_STRIDE;
    data.setUint32(offset, a, true);
    data.setUint32(offset + 4, b, true);
    if (state === 0) {
      data.setUint16(offset + 8, 100, true);
      data.setUint16(offset + 10, 100, true);
    }
    data.setUint8(offset + 12, state);
    data.setUint8(offset + 13, flags);
  });
  const paint = (which: GridPair) => {
    const pixels = differencePixels(which);
    expect(pixels).toHaveLength(cells.length * 4);
    return cells.map((_, index) => Array.from(pixels.subarray(index * 4, index * 4 + 4)));
  };
  const scale = paint({ ...pair, data, width: cells.length });
  const product = paint({ ...pair, eventId: "another", pair: "product", data, width: cells.length });
  expect(scale).toEqual([
    [255, 221, 131, 255], [255, 221, 131, 255], [255, 221, 131, 255],
    [239, 142, 34, 255], [239, 142, 34, 255], [182, 49, 96, 255], [182, 49, 96, 255],
    [59, 13, 63, 255], [59, 13, 63, 255],
    ...Array.from({ length: 7 }, () => [119, 126, 135, 255]),
  ]);
  for (const kind of ["coastal", "fine"] as const) {
    const alt = { ...pair, pair: kind, data, width: cells.length };
    expect(paint(alt)).toEqual(scale);
    const key = renderToStaticMarkup(<GridDifferenceKey pair={alt}/>);
    expect(key).toContain("Absolute difference (minutes)");
    expect(key).toContain("ETOPO2v2c 2′");
    expect(key).toContain(kind === "coastal" ? "Coarsened ETOPO2v2c 4′" : "Filtered GEBCO 2025 2′");
    expect(key).toContain("native ETOPO 2′ vs GEBCO 6′ check");
    expect(key).toContain("30 h");
    expect(key).toContain("60 min");
  }
  expect(product).toEqual(scale);
  expect(paint({ ...pair, pair: "bathymetry", data, width: cells.length })).toEqual(scale);
});

it("paints source direction from native flags even when both displayed seconds tie", () => {
  const data = new DataView(new ArrayBuffer(5 * CELL_STRIDE));
  // Same, north earlier, north later, north later (another size band), withheld.
  for (const [index, flags] of [0, 0x14, 0x18, 0x0a, 0].entries()) {
    const offset = index * CELL_STRIDE;
    if (index === 4) data.setUint8(offset + 12, 7);
    else {
      data.setUint32(offset, 700, true);
      data.setUint32(offset + 4, index === 3 ? 1600 : 700, true);
      data.setUint16(offset + 8, 100, true);
      data.setUint16(offset + 10, 100, true);
      data.setUint8(offset + 13, flags);
    }
  }
  const pixels = differencePixels({ ...pair, pair: "source", width: 5, data });
  expect([...pixels]).toEqual([
    68, 66, 89, 255, 33, 178, 210, 255, 244, 161, 70, 255, 244, 161, 70, 255, 119, 126, 135, 255,
  ]);
});
