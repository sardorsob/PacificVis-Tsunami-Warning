import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, expect, it, vi } from "vitest";
import { noRecordsView, sliceView, type SliceStation } from "../slices";
import type { EventEntry } from "../types";
import { afterSimulationFrame, availableSimulation, SimulationControls, simulationFromEntry, simulationHistory, stationLink } from "./Simulation";
import { StoryView, type StoryViewProps } from "./StoryView";

afterEach(() => vi.unstubAllGlobals());

it("keeps calculated elapsed time distinct from the provider progression", () => {
  vi.stubGlobal("__LOCAL_TRAVEL_IDS__", ["usp000d3ka"]);
  expect(availableSimulation("usp000d3ka")).toBe(true);
  const html = renderToStaticMarkup(<SimulationControls travel level={13} max={180} playing={false}
    status="ready" reduced onToggle={() => {}} onSeek={() => {}} onRetry={() => {}}/>);
  expect(html).toContain("2 h 10 min");
  expect(html).toContain("Advance 10 minutes");
  expect(html).not.toMatch(/% of model|UTC/);
});

it("waits for a slow raster to display the selected level before advancing", () => {
  vi.useFakeTimers();
  try {
    const advance = vi.fn();
    afterSimulationFrame(44, 45, advance);
    vi.advanceTimersByTime(500);
    expect(advance).not.toHaveBeenCalled();
    afterSimulationFrame(45, 45, advance);
    vi.advanceTimersByTime(500);
    expect(advance).toHaveBeenCalledTimes(1);
  } finally {
    vi.useRealTimers();
  }
});

it("only offers the simulation for an event in the local catalog", () => {
  vi.stubGlobal("__LOCAL_SIMULATION_IDS__", ["usp0008rpa"]);
  expect(availableSimulation("usp0008rpa")).toBe(true);
  expect(availableSimulation("unlisted-event")).toBe(false);
});

it("scrubs model levels, not hours, and offers a step when reduced motion is requested", () => {
  const html = renderToStaticMarkup(<SimulationControls level={45} max={180} status="ready" playing={false} reduced
    onToggle={() => {}} onSeek={() => {}} onRetry={() => {}}/>);
  expect(html).toContain('aria-valuetext="25% of model progression"');
  expect(html).toContain('aria-label="Advance one model level"');
  expect(html).not.toContain("UTC");
});

it("shares the clock control layout but replays model levels without adding hours", () => {
  const end = (reduced: boolean) => renderToStaticMarkup(<SimulationControls level={180} max={180} status="ready" playing={false}
    reduced={reduced} onToggle={() => {}} onSeek={() => {}} onRetry={() => {}}/>);
  expect(end(false)).toContain('aria-label="Replay simulation"');
  expect(end(false)).toContain('class="story-clockbar__track"');
  expect(end(false)).not.toMatch(/UTC|story-clockbar__ticks/);
  expect(end(true)).toMatch(/<button[^>]*disabled=""[^>]*>\+1</);
});

it("distinguishes a fresh Map opening from explicit station and time links", () => {
  expect(stationLink("?view=explore&event=usp0008rpa")).toBe(false);
  expect(stationLink("?view=explore&selected=1617760")).toBe(true);
  expect(stationLink("?view=explore&t=0")).toBe(true);
});

it("restores the entry's mode on refresh and Back, without changing a shared station link", () => {
  const id = "usp0008rpa";
  const explore = `?event=${id}&view=explore&selected=1&pinned=&window=day&product=raw_value&t=0&cmp=0&step=explore`;
  const initial = `?event=${id}&view=explore&cmp=0&step=explore`;
  const simulation = { step: "explore", prev: null, ...simulationHistory(id, true) };
  const reports = { ...simulation, ...simulationHistory(id, false) };
  expect(simulationFromEntry(initial, id, null)).toBe(true);
  expect(simulationFromEntry(explore, id, simulation)).toBe(true);
  expect(simulationFromEntry(explore, id, reports)).toBe(false);
  expect(simulationFromEntry(explore, id, null)).toBe(false);
  expect(simulationFromEntry(explore, "another-event", simulation)).toBe(false);
});

it("opens only one clock and keeps both map modes reachable on desktop and mobile", () => {
  const entry: EventEntry = { event_id: "usp0008rpa", label: "Aitape, Papua New Guinea", origin_time_utc: "1998-07-17T08:49:13.280Z",
    magnitude: 7, magnitude_type: "mw", latitude: -2.961, longitude: 141.926, records: null, layers: null, arrivals: null };
  const manifest = noRecordsView(entry), noop = () => {};
  const props: StoryViewProps = {
    manifest, geometry: { points: [{ id: entry.event_id, x: 0, y: 0 }], coastline: [] }, geometryError: null, layers: null,
    layersError: null, layersPending: null, state: { view: "story", ...manifest.default_state }, selected: null, pinned: null,
    onRetryLayers: noop, onOpenEvidence: noop, onRetryStation: noop, onRetryGeometry: noop,
    params: { step: "explore", t: 0, at: null, compare: false, z: 1, from: null }, onNav: noop, restoreKey: 0,
    evidenceOpen: false, issues: [], onDismissIssues: noop, onState: noop, entry, events: [entry], onEvent: noop, onAllEvents: noop,
  };
  vi.stubGlobal("__LOCAL_SIMULATION_IDS__", [entry.event_id]);
  const lensRadius = (html: string) => Number(html.match(/id="story-lens-a"><circle [^>]* r="([^"]+)"/)?.[1]);
  for (const initialSize of [{ w: 1440, h: 900 }, { w: 390, h: 844 }]) {
    const model = renderToStaticMarkup(<StoryView {...props} initialSize={initialSize}/>);
    expect(model).toContain('aria-pressed="true">Simulation');
    expect(model).toContain('aria-pressed="false">Station reports');
    expect(model).toContain("Independent of station time");
    if (initialSize.w === 390) {
      expect(model.indexOf('aria-label="Event"')).toBeGreaterThan(model.indexOf('aria-label="Simulation playback"'));
      expect(model.indexOf('aria-label="Event"')).toBeLessThan(model.indexOf('class="story-sim-legend"'));
    }
    expect(model).toContain("possible delayed submarine slump");
    expect(model).not.toMatch(/UTC|Story clock|No published travel-time contours|Station report replay/);
    const linked = renderToStaticMarkup(<StoryView {...props} initialSize={initialSize} simulationMode={false}/>);
    expect(linked).toContain('aria-pressed="false">Simulation');
    expect(linked).toContain('aria-pressed="true">Station reports');
    expect(linked).toContain('aria-label="Story clock"');
    expect(linked).not.toContain('aria-label="Simulation playback"');
    expect(lensRadius(model)).toBe(initialSize.w === 390 ? 53 : lensRadius(linked));
    expect(lensRadius(linked)).toBeCloseTo(initialSize.w === 390 ? 81.9 : 108);
    expect(model.match(/class="story-lens-title" style="[^"]+"/)?.[0]).toBe(linked.match(/class="story-lens-title" style="[^"]+"/)?.[0]);
  }

  const station: SliceStation = { station_id: "1", display_station_key: "coops:1", name: "Test pier", product: "one_minute_water_level",
    latitude: -3, longitude: 142, units: "m", vertical_datum: "unknown", source: { source_id: "test", sha256: "0".repeat(64), url: null },
    coverage_fraction: 1, longest_supported_minutes: 60, coverage_rule_id: "test", rows: 60 };
  const withStation = sliceView({ event: manifest.event, bundle_id: "test", schema_version: "2", exporter_version: "1",
    evidence_state: "internal_descriptive_only", release: { release_id: "test", arrival_comparison_allowed: false, physical_arrival_records_released: 0,
      continuous_nctr_field: "blocked_no_proxy", allowed_uses: [], prohibited_uses: [] },
    window: { id: "display", label: "Test window", start_utc: entry.origin_time_utc, end_utc_exclusive: "1998-07-18T11:00:00Z" },
    default_station_id: station.station_id, stations: [station], assets: [], geometry_path: "geometry.json", input_fingerprints: [],
    config_sha256: "0".repeat(64), accounting: { station_count: 1, rows: 60 } });
  const stationModel = renderToStaticMarkup(<StoryView {...props} manifest={withStation} state={{ view: "story", ...withStation.default_state }}
    geometry={{ points: [{ id: entry.event_id, x: 0, y: 0 }, { id: station.station_id, x: 1e6, y: 0 }], coastline: [] }}
    initialSize={{ w: 390, h: 844 }}/>);
  expect(stationModel).toContain('class="story-lens-title__name">Test pier');
  expect(stationModel).toContain('class="story-label story-label--strong">Test pier</text>');
  expect(stationModel).toContain('class="story-lens-title__sub">Station location');
});
