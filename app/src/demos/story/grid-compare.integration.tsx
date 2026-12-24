import { useState } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { currentGridSession, GridCompare, restoreGridView, useGridComparison } from "./GridCompare";
import { GridDifferenceKey } from "./GridDifference";
import { GridReadout } from "./GridReadout";
import { samplePair } from "./gridSample";
import { availableGridPair, independentGridComparison, type GridPair } from "./gridPair";
import { toMap } from "./StoryMap";

const eventId = "us10006jbi";
const request = { eventId, kind: "scale" } as const;
const entry = { view: { k: 0.0001, tx: 1320, ty: 105 }, cx: 860, cy: 360, fitK: 0.00005, userMoved: true, station: "A" };
const opened = { request, restoreKey: 0, view: "difference", step: 45, entry } as const;
const data = new DataView(new ArrayBuffer(14));
data.setUint32(0, 120, true);
data.setUint32(4, 180, true);
data.setUint16(8, 1400, true);
data.setUint16(10, 1500, true);
data.setUint8(13, 8);
const pair: GridPair = { eventId, pair: "scale", width: 1, height: 1, data };

afterEach(() => vi.unstubAllGlobals());

describe("local comparison with partial availability", () => {
  const earlyShingu = "usp000d3ka", lateShingu = "usp000d3mb";

  function preview(selected: string, includeNorth = false, switchToNorth = false) {
    vi.stubGlobal("__LOCAL_GRID_PAIRS__", [
      { eventId, pair: "scale" }, { eventId, pair: "product" },
      { eventId: earlyShingu, pair: "scale" }, { eventId: lateShingu, pair: "product" },
      ...(includeNorth ? [{ eventId, pair: "source" }, { eventId: "usp0008mdk", pair: "source" }] : []),
    ]);
    function OpenComparison() {
      const c = useGridComparison(selected, 0);
      const [stage, setStage] = useState(0);
      if (stage === 0) {
        c.open(45, entry);
        setStage(1);
      } else if (stage === 1 && switchToNorth) {
        c.selectPair("source");
        c.selectGrid("alternate");
        setStage(2);
      }
      return c.active ? <GridCompare comparison={{ ...c, status: "ready" }} onClose={() => {}}/> : null;
    }
    return renderToStaticMarkup(<OpenComparison/>);
  }

  it("opens the product pair when it is the only approved pair for this event", () => {
    const html = preview(lateShingu);
    expect(availableGridPair(lateShingu)).toBe(true);
    expect(html).toMatch(/aria-pressed="true"[^>]*>Grid products<\/button>/);
    expect(html).toMatch(/disabled=""[^>]*>Resolution<\/button>/);
    expect(html).toContain("GEBCO 6′");
  });

  it("opens Resolution and explicitly disables the other event's product pair", () => {
    const html = preview(earlyShingu);
    expect(availableGridPair(earlyShingu)).toBe(true);
    expect(html).toMatch(/aria-pressed="true"[^>]*>Resolution<\/button>/);
    expect(html).toMatch(/disabled=""[^>]*>Grid products<\/button>/);
    expect(html).toContain("ETOPO 6′");
  });

  it("keeps Resolution as the default with both pairs, and does not open without either", () => {
    const html = preview(eventId);
    expect(html).toMatch(/aria-pressed="true"[^>]*>Resolution<\/button>/);
    expect(html).not.toContain('disabled=""');
    expect(html).not.toContain(">Starting cell</button>");
    expect(preview("usp0007jcu")).toBe("");
    expect(availableGridPair("usp0007jcu")).toBe(false);
  });

  it("offers checked legacy north, preserves the Resolution default and uses the entry step", () => {
    expect(preview(eventId, true)).toMatch(/aria-pressed="true"[^>]*>Resolution<\/button>/);
    const html = preview(eventId, true, true);
    expect(html).toMatch(/aria-pressed="true"[^>]*>Starting cell<\/button>/);
    expect(html).toMatch(/aria-pressed="true"[^>]*>North start<\/button>/);
    expect(html).toContain('aria-label="Snapshot time since earthquake"');
    expect(html).toContain('aria-valuetext="7 h 30 min"');
    expect(html).toContain("Hypothetical point-source estimates");
    expect(html).toContain("same elapsed zero");
    expect(html).not.toContain("independent snapshot");
    expect(independentGridComparison(eventId)).toBe(false);

    const sourceOnly = preview("usp0008mdk", true);
    expect(sourceOnly).toMatch(/aria-pressed="true"[^>]*>Starting cell<\/button>/);
    expect(sourceOnly).toMatch(/aria-pressed="true"[^>]*>Reference start<\/button>/);
  });
});

describe("independent point-source scenarios", () => {
  const sourceEventId = "usp000bnvq";

  function preview(kinds: string[], snapshot = false) {
    vi.stubGlobal("__LOCAL_GRID_PAIRS__", kinds.map(pair => ({ eventId: sourceEventId, pair })));
    function OpenComparison() {
      const c = useGridComparison(sourceEventId, 0, true);
      const [stage, setStage] = useState(0);
      if (stage === 0) {
        c.open(45, entry);
        setStage(1);
      } else if (stage === 1 && snapshot) {
        c.selectGrid("alternate");
        setStage(2);
      }
      return c.active ? <GridCompare comparison={{ ...c, status: "ready" }} scenario onClose={() => {}}/> : null;
    }
    return renderToStaticMarkup(<OpenComparison/>);
  }

  it("opens Product in Difference and uses a snapshot independent of the previous frame", () => {
    const html = preview(["product", "scale", "source"]);
    expect(html).toMatch(/aria-pressed="true"[^>]*>Grid products<\/button>/);
    expect(html).toMatch(/aria-pressed="true"[^>]*>Difference<\/button>/);
    expect(html).not.toContain('type="range"');
    expect(preview(["product", "scale", "source"], true)).toContain('aria-valuetext="1 h 0 min"');
  });

  it("gates the fourth pair by event and retains the established scenario default", () => {
    expect(preview(["product", "scale", "source", "bathymetry"])).toMatch(/aria-pressed="true"[^>]*>Grid products/);
    const html = preview(["bathymetry"]);
    expect(html).toMatch(/aria-pressed="true"[^>]*>Bathymetry at 6′/);
    expect(html).toMatch(/aria-pressed="true"[^>]*>Difference/);
    expect(availableGridPair(sourceEventId)).toBe(true);
    expect(availableGridPair(eventId, "bathymetry")).toBe(false);
  });

  it("keeps a partial cohort usable and does not confuse the north start with a different grid", () => {
    const productOnly = preview(["product"]);
    expect(productOnly).toMatch(/disabled=""[^>]*>Bathymetry at 6′/);
    expect(productOnly).toMatch(/disabled=""[^>]*>Resolution<\/button>/);
    expect(productOnly).toMatch(/disabled=""[^>]*>Starting cell<\/button>/);

    const html = preview(["source"], true);
    expect(availableGridPair(sourceEventId)).toBe(true);
    expect(html).toMatch(/aria-pressed="true"[^>]*>North start<\/button>/);
    expect(html).toContain("Reference start");
    expect(html).toContain("Hypothetical point-source estimates");
    expect(html).toContain("~3.7 km between cell centers");
    expect(html).toContain("same elapsed zero");
    expect(html).toContain("Not a corrected epicentre or a rupture model.");
  });

  it("retains source direction below a minute and gives shared-screen gaps a nonnumeric gray state", () => {
    const source: GridPair = { ...pair, eventId: sourceEventId, pair: "source", width: 3, data: new DataView(new ArrayBuffer(42)) };
    for (const [cell, direction] of [0x14, 0x18].entries()) {
      const offset = cell * 14;
      source.data.setUint32(offset, 4097, true);
      source.data.setUint32(offset + 4, 4097, true);
      source.data.setUint16(offset + 8, 1400, true);
      source.data.setUint16(offset + 10, 1400, true);
      source.data.setUint8(offset + 13, direction);
    }
    source.data.setUint8(40, 7);
    const read = (x: number) => renderToStaticMarkup(<GridReadout pair="source" settled reading={samplePair(source, [x, -8490000])}/>);
    expect(read(-17190000)).toContain("North start earlier by &lt;1 min");
    expect(read(-17170000)).toContain("North start later by &lt;1 min");
    expect(read(-17150000)).toContain("No estimates: Gap over 60 minutes in this pair or the ETOPO–GEBCO check.");
    const key = renderToStaticMarkup(<GridDifferenceKey pair={source}/>);
    expect(key).toContain("ETOPO2v2c 2′");
    expect(key).toContain("reference vs north start");
    expect(key).toContain("60 min in this pair or the ETOPO–GEBCO check");
    for (const label of ["North start earlier", "North start later", "Same elapsed time"]) expect(key).toContain(label);
    expect(key).not.toContain("0–&lt;5");
  });
});

describe("Gisborne grid comparison session", () => {
  it("accepts only the current pair request, not an old pair or retry", () => {
    const loaded = { request, data: pair };
    expect(currentGridSession(eventId, 0, opened, loaded).current?.data).toBe(pair);
    for (const request of [{ eventId, kind: "product" }, { eventId, kind: "scale" }] as const) {
      const switching = { ...opened, request };
      expect(currentGridSession(eventId, 0, switching, loaded).current).toBeNull();
    }
  });

  it("does not carry the previous grid or inspection state onto another event or history entry", () => {
    const loaded = { request, data: pair };
    expect(currentGridSession("other-event", 0, opened, loaded)).toMatchObject({ session: null, current: null });
    expect(currentGridSession(eventId, 1, opened, loaded)).toMatchObject({ session: null, current: null });
    expect(currentGridSession(eventId, 0, null, loaded)).toMatchObject({ session: null, current: null });
  });

  it("restores the entry camera exactly, and preserves its center and relative zoom after resize", () => {
    expect(restoreGridView(entry, { cx: 860, cy: 360, fitK: 0.00005 })).toEqual(entry.view);
    const resized = { cx: 195, cy: 211, fitK: 0.000025 };
    const restored = restoreGridView(entry, resized);
    expect(restored.k / resized.fitK).toBe(2);
    expect(toMap(restored, resized.cx, resized.cy)).toEqual([-4600000, 2550000]);
  });

  it("shows full paired values and minute bands instead of a clock in Difference", () => {
    const noop = () => {};
    const comparison: ReturnType<typeof useGridComparison> = {
      active: true, kind: "scale", view: "difference", step: 45, status: "ready", pair, image: null, entry,
      availablePairs: { scale: true, product: true, source: false, bathymetry: false },
      open: noop, close: noop, selectPair: noop, selectGrid: noop, seek: noop, retry: noop,
    };
    const html = renderToStaticMarkup(<>
      <GridCompare comparison={comparison} onClose={noop}/>
      <GridReadout reading={samplePair(pair, [-17190000, -8490000])} settled pair="scale"/>
      <GridDifferenceKey pair={pair}/>
    </>);
    expect(html).toContain("Absolute difference (minutes)");
    expect(html).toContain("Gray: withheld");
    expect(html).toContain("Two estimates, not observations");
    expect(html).toContain("2 min · 1,400 m");
    expect(html).toContain("3 min · 1,500 m");
    expect(html).toContain("ETOPO 2′ earlier by about 1 min");
    expect(html).not.toContain("Snapshot time since earthquake");
  });
});
