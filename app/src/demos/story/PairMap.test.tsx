import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { PairMap } from "./PairMap";
import { hourPaths, type ContourFeature } from "./layers";
import type { MapStation } from "./StoryMap";

const west: MapStation = { id: "w", name: "West Harbor, Region", xy: [-945_000, 90_000], type: "record" };
const east: MapStation = { id: "e", name: "East Harbor, Region", xy: [-840_000, 125_000], type: "record" };
const render = (primary: MapStation, secondary: MapStation, zoom = 1, contours: ContourFeature[] = [], t = 2) => renderToStaticMarkup(<PairMap
  primary={primary} secondary={secondary} zoom={zoom} t={t} svgRef={{ current: null }} onSwap={() => {}}
  stage={{ stations: [primary, secondary], stationIds: [primary.id, secondary.id], epicentre: [0, 0],
    coastline: { parts: [], closed: [] }, contours, paths: hourPaths(contours), anchors: new Map(), detail: undefined }}
/>);
const leads = (html: string) => [...html.matchAll(/<line class="pair-map__leader [^"]*" x1="([^"]+)" y1="([^"]+)" x2="([^"]+)" y2="([^"]+)"/g)]
  .map(([, x1, y1, x2, y2]) => [x1, y1, x2, y2].map(Number));

describe("paired station insets", () => {
  it("keeps their physical order when A and B swap, and names the new focus action", () => {
    const initial = render(west, east), swapped = render(east, west);
    expect(initial).toMatch(/A West Harbor.*B East Harbor/);
    expect(swapped).toMatch(/B West Harbor.*A East Harbor/);
    expect(swapped).toContain('aria-label="Make West Harbor, Region station A"');
    expect(swapped).toContain("Station B: West Harbor, Region");
  });

  it.each([.7, 1.6])("keeps accurate, visible leader origins at zoom %s", zoom => {
    for (const [dx, dy] of [[1, 3], [0, 200_000], [0, 6_000_000], [4_500_000, -6_000_000], [0, 0]]) {
      const station = { ...east, xy: [west.xy[0] + dx, west.xy[1] + dy] as MapStation["xy"] };
      const html = render(west, station, zoom), connections = leads(html);
      expect(connections).toHaveLength(2);
      const [[x1, y1, left], [x2, y2, right]] = connections;
      expect(x1).toBeGreaterThan(left + 102);
      expect(x2).toBeLessThan(right - 102);
      expect(y1).toBeGreaterThan(110);
      expect(y2).toBeLessThan(245);
      if (dx === 0) expect(x1).toBe(x2);
      if (dy === 0) expect(y1).toBe(y2);
      if (Math.abs(dy) > 100) expect(Math.sign(y2 - y1)).toBe(Math.sign(dy));
      expect(html).not.toMatch(/NaN|Infinity/);
    }
  });

  it("gives a distant pair a visible span on the connector map", () => {
    const [[x1, y1], [x2, y2]] = leads(render(
      { ...west, xy: [-5_000_000, -2_500_000] },
      { ...east, xy: [-945_000, 90_000] },
    ));
    expect(Math.hypot(x2 - x1, y2 - y1)).toBeGreaterThan(90);
  });

  it("labels only real published contour crossings and shares the clock-linked world", () => {
    const contours: ContourFeature[] = [{ hours: 7, index: false, parts: [[[-900_000, -900_000], [-900_000, 900_000]]] }];
    expect(render(west, east, 1, contours)).not.toContain("pair-map__hour");
    const html = render(west, east, 1, contours, 7);
    expect(html).toMatch(/class="pair-map__hour".*>7 h<\/text>/);
    expect(html).toContain('class="story-contour" data-h="7"');
    expect(html.match(/href="#story-world"/g)).toHaveLength(3);
  });
});
