import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { Lens } from "./Lens";
import type { MapStation } from "./StoryMap";

const station = (id: string, name: string, xy: MapStation["xy"]): MapStation => ({ id, name, type: "record", xy });
const render = (stations: MapStation[], variant: "a" | "b" = "a", stationId?: string) =>
  renderToStaticMarkup(<svg><Lens id="lens" view={{ k: 1, tx: 0, ty: 0 }} cx={120} cy={120}
    centre={[0, 0]} r={112} mag={1} stations={stations} epicentre={[999, 999]} variant={variant} stationId={stationId}/></svg>);

describe("lens station labels", () => {
  it("keeps the active label over a competing label and leaves every marker visible", () => {
    const html = render([
      station("kawaihae", "Kawaihae", [-5, 0]),
      station("hilo", "Hilo, Hilo Bay, Kuhio Bay", [10, 0]),
    ], "a", "hilo");

    expect(html).toContain(">Hilo, Hilo Bay, Kuhio Bay</text>");
    expect(html).not.toContain(">Kawaihae</text>");
    expect(html.match(/class="story-marker /g)).toHaveLength(2);
    expect(html).not.toContain('stroke="var(--story-b)"');
  });

  it("hides a name behind a neighboring marker but still labels isolated stations in A", () => {
    const stations = [
      station("honolulu", "Honolulu", [-22, 0]),
      station("neighbor", "Neighbor", [-22, 18]),
      station("kahului", "Kahului", [32, -42]),
    ];

    expect(render(stations)).not.toContain(">Honolulu</text>");
    expect(render(stations)).toContain(">Kahului</text>");
    const b = render(stations, "b", "kahului");
    expect(b).not.toContain("story-label");
    expect(b).toContain('stroke="var(--story-b)"');
  });
});
