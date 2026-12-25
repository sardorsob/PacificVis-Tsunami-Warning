import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { GridReadout } from "./GridReadout";
import { CELL_STRIDE, type CellReading, type GridPair, type PairKind } from "./gridPair";
import { samplePair } from "./gridSample";
import type { Pt } from "./layers";

function fixture(): GridPair {
  return { eventId: "us10006jbi", pair: "product", width: 1720, height: 850,
    data: new DataView(new ArrayBuffer(1720 * 850 * CELL_STRIDE)) };
}

function writeCell(pair: GridPair, col: number, row: number) {
  const at = (row * 1720 + col) * CELL_STRIDE;
  pair.data.setUint32(at, 1800, true);
  pair.data.setUint32(at + 4, 2400, true);
  pair.data.setUint16(at + 8, 1100, true);
  pair.data.setUint16(at + 10, 1200, true);
  pair.data.setUint8(at + 13, 9);
}

const valid = { state: "valid", aSeconds: 1800, bSeconds: 2400, aDepthM: 1100, bDepthM: 1200,
  band: 1, direction: "later", underMinute: false } satisfies CellReading;
const render = (reading: CellReading | null, settled = true, pair: PairKind = "product") =>
  renderToStaticMarkup(<GridReadout reading={reading} settled={settled} pair={pair}/>);

describe("grid lens sampling", () => {
  it.each<[Pt, number, number]>([
    [[0, 0], 860, 425], [[-1800342, 4623193], 769, 656],
    [[-17200000, -8500000], 0, 0], [[17190000, 8490000], 1719, 849],
  ])("reads the row-major cell beneath SVG point %j", (centre, col, row) => {
    const pair = fixture();
    writeCell(pair, col, row);
    expect(samplePair(pair, centre)).toEqual(valid);
  });

  it.each<Pt>([[17200000, 0], [-17200001, 0], [0, 8500000], [0, -8500001], [0, NaN]])(
    "withholds %j, %j instead of clamping or wrapping", (x, y) => {
      expect(samplePair(fixture(), [x, y])).toEqual({ state: "withheld", reason: "Outside the grid" });
    },
  );

  it("shows a masked cell's reason without displaying zero values", () => {
    const pair = fixture();
    pair.data.setUint8((656 * 1720 + 769) * CELL_STRIDE + 12, 4);
    const html = render(samplePair(pair, [-1800342, 4623193]));
    expect(html).toContain("Mixed or coastal cell");
    expect(html).not.toMatch(/\d (?:min|m)\b/);
  });
});

describe("grid lens readout", () => {
  it("names both grids with approximate elapsed times and depths", () => {
    const html = render(valid);
    expect(html).toContain("ETOPO2v2c 2′");
    expect(html).toContain("GEBCO 2025 6′");
    expect(html).toContain("At this map cell · 20 km");
    expect(html).toContain("Approx. elapsed times and depths");
    expect(html).not.toMatch(/>[AB] · /);
    for (const value of ["30 min", "40 min", "1,100 m", "1,200 m", "ETOPO 2′ earlier by about 10 min"]) {
      expect(html).toContain(value);
    }
    expect(render(valid, true, "scale")).toContain("Coarsened ETOPO2v2c 6′");
  });

  it("keeps the two coastal alternatives distinct in the lens", () => {
    for (const kind of ["coastal", "fine"] as const) {
      const later = render(valid, true, kind);
      expect(later).toContain("ETOPO2v2c 2′");
      expect(later).toContain("ETOPO 2′ earlier");
      expect(later).toContain(kind === "coastal" ? "Coarsened ETOPO2v2c 4′" : "Filtered GEBCO 2025 2′");
      expect(later).toContain("1,100 m");
      expect(later).toContain("1,200 m");
      const earlier = render({ ...valid, aSeconds: 2400, bSeconds: 1800, direction: "earlier" }, true, kind);
      expect(earlier).toContain(kind === "coastal" ? "ETOPO 4′ earlier" : "GEBCO 2′ earlier");
    }
  });

  it("names both 6′ grids and uses GEBCO minus ETOPO for the lens direction", () => {
    const later = render(valid, true, "bathymetry");
    expect(later).toContain("Coarsened ETOPO2v2c 6′");
    expect(later).toContain("GEBCO 2025 6′");
    expect(later).toContain("ETOPO 6′ earlier by about 10 min");
    expect(later).not.toContain("2′");
    const earlier = render({ ...valid, aSeconds: 2400, bSeconds: 1800, direction: "earlier" }, true, "bathymetry");
    expect(earlier).toContain("GEBCO 6′ earlier by about 10 min");
  });

  it("describes an exact tie as the same elapsed time", () => {
    expect(render({ ...valid, bSeconds: 1800, band: 0, direction: "equal" })).toContain("Same elapsed time");
  });

  it("explains when the gap rounds differently than subtracting the displayed times", () => {
    const html = render({ ...valid, aSeconds: 14892, bSeconds: 15042, band: 0 });
    for (const value of ["4 h 8 min", "4 h 11 min", "about 3 min"]) expect(html).toContain(value);
    const different = render({ ...valid, aSeconds: 14898, bSeconds: 15042, band: 0 });
    for (const value of ["4 h 8 min", "4 h 11 min", "about 2 min", "Times and gap rounded separately."]) {
      expect(different).toContain(value);
    }
    expect(html).not.toContain("Times and gap rounded separately.");
  });

  it("preserves the earlier grid for a nonzero gap encoded as a tie", () => {
    const html = render({ ...valid, bSeconds: 1800, band: 0, direction: "earlier", underMinute: true });
    expect(html).toContain("GEBCO 6′ earlier by &lt;1 min");
    expect(html).toContain("Times and gap rounded separately.");
    expect(render({ ...valid, bSeconds: 1800, band: 0, direction: "earlier", underMinute: true }, true, "scale"))
      .toContain("Coarsened 6′ earlier by &lt;1 min");
    expect(html).not.toContain("Same elapsed time");
  });

  it("keeps the underlying band when approximate seconds hit a band boundary", () => {
    expect(render({ ...valid, bSeconds: 2100, band: 0 })).toContain("ETOPO 2′ earlier by &lt;5 min");
    expect(render({ ...valid, bSeconds: 2100, band: 1 })).toContain("ETOPO 2′ earlier by about 5 min");
  });

  it("keeps a polite live region mounted without announcing readings during movement", () => {
    const moving = render(valid, false);
    expect(moving).toContain('aria-live="polite"');
    expect(moving).not.toContain("30 min");
    expect(render(valid)).toMatch(/aria-live="polite"[^>]*>.*30 min/);
  });
});
