import { useState } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { currentGridSession, GridCompare, restoreGridView, useGridComparison } from "./GridCompare";
import { GridDifferenceKey } from "./GridDifference";
import { GridReadout } from "./GridReadout";
import { samplePair } from "./gridSample";
import { availableGridPair, type GridPair } from "./gridPair";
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

  function preview(selected: string) {
    vi.stubGlobal("__LOCAL_GRID_PAIRS__", [
      { eventId, pair: "scale" }, { eventId, pair: "product" },
      { eventId: earlyShingu, pair: "scale" }, { eventId: lateShingu, pair: "product" },
    ]);
    function OpenComparison() {
      const c = useGridComparison(selected, 0);
      const [opened, setOpened] = useState(false);
      if (!opened) {
        c.open(45, entry);
        setOpened(true);
      }
      return c.active ? <GridCompare comparison={c} onClose={() => {}}/> : null;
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
    expect(preview("usp0007jcu")).toBe("");
    expect(availableGridPair("usp0007jcu")).toBe(false);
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
      availablePairs: { scale: true, product: true },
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
