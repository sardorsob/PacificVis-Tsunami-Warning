import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { WorldDefs } from "./StoryMap";
import { validateCoastline } from "./layers";
import fineLand from "./land-50m.svgpath?raw";

describe("Pacific land fill", () => {
  it("keeps relief and borders on fine land and removes the conflicting coarse stroke", () => {
    const coastline = { parts: [], closed: [] };
    const detail = { land: "M0 0L8 0L0 8Z", borders: "M1 2L1 3", relief: "shade.webp" };
    const render = (show: boolean) => renderToStaticMarkup(<svg><WorldDefs coastline={coastline}
      contours={[]} paths={new Map()} initialT={0} detail={show ? detail : undefined}/></svg>);
    const map = render(true);
    expect(map).toContain('data-land="50m"');
    expect(map).toContain('clip-path="url(#events-land-clip)"');
    expect(map).toContain('href="shade.webp"');
    expect(map).toContain('d="M1 2L1 3"');
    expect(map).not.toContain('class="story-coast"');
    expect(render(false)).not.toContain("events-land-clip");
  });
  it.each(["50m", "110m"])("uses reviewed %s land instead of closing an open coastline", scale => {
    const source_id = `natural-earth-${scale}-coastline`;
    const coast = validateCoastline({ schema_version: "1", source_id,
      parts: [[[1, 2], [2, 3], [3, 4]]], closed: [false] },
      { coastline_source_id: source_id, accounting: { coastline_parts: 1 } });
    if (scale === "50m") coast.fineLand = fineLand;
    const render = () => renderToStaticMarkup(<svg><WorldDefs coastline={coast} contours={[]} paths={new Map()} initialT={0}/></svg>);
    const markup = render();
    expect(markup).toContain(`data-land="${scale}"`);
    expect(markup).toContain('fill-rule="evenodd"');
    expect(markup).not.toContain("M1 -2L2 -3L3 -4Z");
    delete coast.fineLand;
    expect(render().includes('data-land="110m"')).toBe(true);
  });
});
