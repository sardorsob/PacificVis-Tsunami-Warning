import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { GridCompare, GridSnapshotLegend, snapshotPixels, type useGridComparison } from "./GridCompare";
import type { GridPair } from "./gridPair";

it("shows only the selected grid's cells that have reached the same ten-minute step", () => {
  const data = new DataView(new ArrayBuffer(42));
  data.setUint32(0, 600, true);
  data.setUint32(4, 601, true);
  data.setUint32(14, 601, true);
  data.setUint32(18, 600, true);
  data.setUint8(40, 4);
  const pair: GridPair = { eventId: "us10006jbi", pair: "scale", width: 3, height: 1, data };
  expect([...snapshotPixels(pair, "reference", 1)]).toEqual([182, 244, 255, 255, 0, 0, 0, 0, 161, 167, 174, 255]);
  expect([...snapshotPixels(pair, "alternate", 1)]).toEqual([0, 0, 0, 0, 182, 244, 255, 255, 161, 167, 174, 255]);
});

const controls = (patch: Partial<ReturnType<typeof useGridComparison>>) => {
  const noop = () => {};
  return renderToStaticMarkup(<GridCompare comparison={{
    active: true, kind: "scale", view: "reference", step: 44, status: "ready", pair: null, image: null, entry: null,
    point: undefined, extendedFine: false, availablePairs: { scale: true, product: true, source: false, bathymetry: false, coastal: false, point: false, fine: false },
    open: noop, close: noop, selectPair: noop, selectGrid: noop, seek: noop, retry: noop, ...patch,
  }} onClose={noop}/>);
};

it("labels each grid and keeps one elapsed value when switching the grid", () => {
  const reference = controls({});
  const fine = controls({ view: "alternate" });
  const product = controls({ view: "alternate", kind: "product" });
  expect(reference).toContain('aria-pressed="true">ETOPO 2′');
  expect(fine).toContain('aria-pressed="true">ETOPO 6′');
  expect(product).toContain('aria-pressed="true">GEBCO 6′');
  for (const html of [reference, fine, product]) {
    expect(html).toContain('aria-valuetext="7 h 20 min"');
    expect(html).not.toContain("Play travel estimates");
  }
});

it("keeps the time stepper inside 0 to 30 hours and gives a way out when loading fails", () => {
  expect(controls({ step: 0 })).toMatch(/aria-label="Back 10 minutes" disabled/);
  expect(controls({ step: 180 })).toMatch(/aria-label="Forward 10 minutes" disabled/);
  const failed = controls({ status: "error" });
  expect(failed).toContain("Retry");
  expect(failed).toContain("Exit grids");
  expect(failed).not.toContain('type="range"');
});

it("offers a static Difference view without snapshot time controls", () => {
  expect(controls({})).toContain('aria-pressed="false">Difference');
  const difference = controls({ view: "difference" });
  expect(difference).toContain('aria-pressed="true">Difference');
  expect(difference).not.toContain("Snapshot time since earthquake");
  expect(difference).toContain("Exit grids");
});

it("explains how grouping depths affects the start and ocean paths in every Resolution view", () => {
  for (const view of ["reference", "alternate", "difference"] as const) {
    const html = controls({ view });
    expect(html).toContain("average depths");
    expect(html).toContain("starting cell");
    expect(html).toContain("water routes");
    for (const kind of ["product", "source"] as const)
      expect(controls({ kind, view })).not.toContain("average depths");
  }
});

it("keeps the same 6′ start in every Bathymetry view and names the native screening pair", () => {
  const kind = "bathymetry";
  for (const view of ["reference", "alternate", "difference"] as const) {
    const html = controls({ kind, view, availablePairs: { scale: true, product: true, source: true, bathymetry: true, coastal: false, point: false, fine: false } });
    expect(html).toContain('aria-pressed="true">Bathymetry at 6′');
    expect(html).toContain("ETOPO 6′");
    expect(html).toContain("GEBCO 6′");
    expect(html).not.toContain("ETOPO 2′");
    for (const text of ["Same 6′ starting cell", "3×3", "area", "masks", "routes", "accuracy"]) expect(html).toContain(text);
  }
  const legend = renderToStaticMarkup(<GridSnapshotLegend kind={kind} date="2016-09-01"/>);
  expect(legend).toContain("Coarsened ETOPO2v2c 6′ vs GEBCO 2025 6′");
  expect(legend).toContain("native ETOPO 2′ vs GEBCO 6′ check");
  expect(legend).toContain("30 h");
  expect(legend).toContain("60 min");
});

it("identifies both gap checks for the Resolution and Bathymetry snapshots", () => {
  const scale = renderToStaticMarkup(<GridSnapshotLegend kind="scale" date="2016-09-01"/>);
  const product = renderToStaticMarkup(<GridSnapshotLegend kind="product" date="2016-09-01"/>);
  expect(scale).toContain("gaps over 60 min in this pair or the ETOPO–GEBCO check");
  expect(product).toContain("gaps over 1 h are hidden");
  expect(product).not.toContain("or the ETOPO–GEBCO check");
});
