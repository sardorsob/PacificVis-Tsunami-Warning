import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { eventsIndex, localFetch, readDataBytes, tohokuEntry } from "./integration-data";
import { loadManifest } from "./loader";
import { loadBasemap, loadGeometry, loadSliceManifest, loadSliceStation, loadStation, loadViewManifest, type SliceRecords, type SliceView } from "./slices";
import { StationCard } from "./StationCard";
import { SliceEvidencePanel } from "./evidence/EvidencePanel";
import { loadLayers } from "./story/layers";

// Records schema 2 on the real local bundles, reached through the index and the browser's own loaders (no fallback, no skip).
const schema2 = eventsIndex.events.filter(e => e.records &&
  (JSON.parse(readDataBytes(`${e.records.bundle_id}/manifest.json`).toString("utf8")) as { schema_version: unknown }).schema_version === "2");

describe("records schema 2 against the local multi-event bundles", () => {
  it("loads every pinned manifest, decodes every station file, and the rows add up", async () => {
    const totals = { events: 0, files: 0, rows: 0, blank: 0, duplicate_rows: 0, duplicates_dropped: 0, outside_window: 0, backward_steps: 0 };
    const empty: string[] = [], backward: string[] = [];
    let largest = { bytes: 0, ms: 0, name: "" };
    for (const entry of schema2) {
      const manifest = await loadSliceManifest(entry, undefined, localFetch); totals.events++;
      let rows = 0;
      for (const station of manifest.stations) {
        const name = `${manifest.bundle_id}/${station.station_id}`, bytes = manifest.assets.find(a => a.path === `stations/${station.station_id}.csv.gz`)!.bytes;
        const start = performance.now(), r = await loadSliceStation(manifest, station.station_id, undefined, localFetch), took = performance.now() - start;
        if (bytes > largest.bytes) largest = { bytes, ms: took, name };
        const c = r.counts; totals.files++; rows += c.rows; totals.blank += c.blank; totals.duplicates_dropped += c.duplicates_dropped;
        totals.outside_window += c.outside_window; totals.backward_steps += c.backward_steps; totals.duplicate_rows += r.rows.filter(x => x.duplicate_timestamp).length;
        if (!c.rows) empty.push(name);
        if (c.backward_steps) backward.push(`${name} ×${c.backward_steps}`);
      }
      expect(rows, entry.event_id).toBe(manifest.accounting.rows); totals.rows += rows;
    }
    console.info("records schema 2 totals", totals, "largest station file", largest);
    expect(totals).toEqual({ events: 13, files: 251, rows: 503_683, blank: 17_311, duplicate_rows: 76, duplicates_dropped: 38, outside_window: 0, backward_steps: 0 });
    expect(empty).toEqual([]);
    expect(backward).toEqual([]);
  }, 120_000);
  it("loads the shared basemap the index pins", async () => {
    const coast = await loadBasemap(eventsIndex, undefined, localFetch);
    expect([coast.parts.length, coast.closed.length]).toEqual([147, 147]);
  });
  it("still loads Tōhoku through the schema-1 path, which the schema-2 reader refuses", async () => {
    expect(schema2.some(e => e.event_id === tohokuEntry.event_id)).toBe(false);
    expect((await loadManifest(tohokuEntry, undefined, localFetch)).schema_version).toBe("1");
    await expect(loadSliceManifest(tohokuEntry, undefined, localFetch)).rejects.toThrow(/fields/); // schema-1 keys, refused before the version
  });
});

const byId = (id: string) => eventsIndex.events.find(e => e.event_id === id)!;
describe("station display names across record bundles", () => {
  it("keeps each original label and uses one display name per station ID", async () => {
    const names = new Map<string, string>();
    for (const entry of eventsIndex.events) {
      if (!entry.records) continue;
      const raw = JSON.parse(readDataBytes(`${entry.records.bundle_id}/manifest.json`).toString("utf8"));
      const view = await loadViewManifest(entry, undefined, localFetch);
      for (const [i, station] of view.stations.entries()) {
        expect(station.source_name ?? station.name).toBe(raw.stations[i].name);
        expect(station.name).not.toMatch(/_/);
        if (names.has(station.station_id)) expect(station.name).toBe(names.get(station.station_id));
        names.set(station.station_id, station.name);
      }
    }
    expect(names.size).toBe(60);
    expect(Object.fromEntries(names)).toMatchObject({
      "9419750": "Crescent City, CA, US", "1617760": "Hilo, HI, US", "21418": "DART 21418",
      "1820000": "Kwajalein, Marshall Islands", saip: "Saipan, Northern Mariana Islands", valp: "Valparaíso, Chile",
    });
  });
  it("uses San Francisco in the atlas and preserves the archive spelling in Rows & sources", async () => {
    const manifest = await loadViewManifest(byId("official20100227063411530_30"), undefined, localFetch) as SliceView;
    const station = manifest.stations.find(s => s.station_id === "9414290")!;
    expect(station.name).toBe("San Francisco, CA, US");
    const records = await loadSliceStation(manifest, station.station_id, undefined, localFetch);
    const html = renderToStaticMarkup(<SliceEvidencePanel {...{ manifest, station, records }} onClose={() => undefined}/>);
    expect(html).toContain("San_Fransico,_CA");
  });
});

describe("the app's records path on the pilot event and the reconstructed record", () => {
  it("opens Illapel through the schema dispatch and the real validators: default station La Jolla, its record, geometry and layers", async () => {
    const illapel = byId("us20003k7a"), m = await loadViewManifest(illapel, undefined, localFetch) as SliceView;
    expect([m.schema_version, m.default_state]).toEqual(["2", { selectedStationId: "9410230", pinnedStationId: null, windowId: "display", productKey: "raw_value" }]);
    expect(m.stations.find(s => s.station_id === "9410230")!.name).toBe("La Jolla, CA, US");
    const r = await loadStation(m, "9410230", undefined, localFetch) as SliceRecords;
    expect(r.counts.rows).toBe(m.stations.find(s => s.station_id === "9410230")!.rows); expect(r.segments.length).toBeGreaterThan(0);
    expect((await loadGeometry(m, illapel, undefined, localFetch)).points).toHaveLength(m.stations.length + 1);
    expect((await loadLayers(illapel, undefined, localFetch)).manifest.contour_source_id).toBe("ncei-ttt-us20003k7a-layer19-geojson");
  });
  it("reconstructs Maule 9413450 from the two populated members despite its empty anchor", async () => {
    const m = await loadViewManifest(byId("official20100227063411530_30"), undefined, localFetch) as SliceView;
    const station = m.stations.find(s => s.station_id === "9413450")!, records = await loadStation(m, "9413450", undefined, localFetch) as SliceRecords;
    expect([station.rows, records.rows.length]).toEqual([2160, 2160]);
    const html = renderToStaticMarkup(<StationCard selection={{ station, status: "ready", records, error: null }} role="selected" windowId="display"
      productKey="raw_value" onOpenEvidence={() => undefined} onRetryStation={() => undefined}/>);
    expect(html).toContain("3 archive files");
    expect(html).not.toContain("This record has no rows in the display window.");
  });
});
