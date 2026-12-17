import { expect, it } from "vitest";
import { eventsIndex, localFetch } from "./integration-data";
import { loadSliceManifest, loadSliceStation } from "./slices";

it("decodes every repaired archive with source boundaries and no unsupported line segments", async () => {
  let files = 0, groups = 0, rows = 0, seenMonterey = false;
  for (const entry of eventsIndex.events) {
    if (!entry.records || entry.event_id === eventsIndex.default_event_id) continue;
    const manifest = await loadSliceManifest(entry, undefined, localFetch);
    for (const station of manifest.stations) {
      if (!station.sources) continue;
      files += station.sources.length;
      groups++;
      const result = await loadSliceStation(manifest, station.station_id, undefined, localFetch);
      rows += result.rows.length;
      for (const segment of result.segments) {
        for (let i = 1; i < segment.length; i++) {
          expect(segment[i].t - segment[i-1].t).toBeGreaterThan(0);
          expect(segment[i].t - segment[i-1].t).toBeLessThanOrEqual(60000);
        }
      }
      if (entry.event_id.startsWith("official201002") && station.station_id === "9413450") {
        expect(result.segments.flat()).toHaveLength(2160);
        seenMonterey = true;
      }
    }
  }
  expect({ files, groups, rows, seenMonterey }).toEqual({ files:48, groups:22, rows:45043, seenMonterey:true });
});
