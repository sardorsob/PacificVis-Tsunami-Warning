import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DemoApp } from "../DemoApp";
import { NoReference, StationCard } from "../StationCard";
import type { DemoGeometry, DemoManifest, DemoState, EventEntry, StationMetadata, StationRecords, StationSelection } from "../types";
import { ClockColumn } from "./ClockColumn";
import type { StoryArrivals } from "./arrivals";
import { ArrivalsView } from "./ArrivalsView";
import type { StoryLayers } from "./layers";
import { ClockBar } from "./ClockBar";
import { NoRecordsPage, PairedView } from "./PairedView";
import { loadLandDetail, useStage } from "./StoryMap";
import { noRecordsView } from "../slices";
import { isValidElement, type ReactElement, type ReactNode } from "react";
import { StepPanel, StoryView, type StoryViewProps } from "./StoryView";
import { STEPS, STORY_EVENT_ID } from "./steps";
import { parseStoryParams, type StoryParams } from "./url";
import { reduce } from "./nav";

// Typed test-only inputs. Never imported by a runtime renderer or scientific bundle.
const STATION_IDS = ["1617760", "1770000", "21413", "21418", "32401", "46411", "9419750", "9461380", "saip", "valp"];
const stations: StationMetadata[] = STATION_IDS.map((station_id, i) => ({
  station_id, source_id: "test-only", station_type: i < 2 ? "dart" : "coastal", name: `Test station ${station_id}`, units: "m",
  vertical_reference: "unknown", horizontal_datum: "unknown", coordinate_order: "longitude,latitude", time_basis: "UTC", latitude: 0, longitude: 0, observation_count: 2,
  products: [
    { key: "raw_value", label: "Test raw measurement", units: "m", available: true },
    { key: "residual_value", label: "Test residual", units: "m", available: false },
    { key: "fitted_value", label: "Test fitted", units: "m", available: false },
  ],
  source: { source_id: "test-only", title: "Test-only source", publisher: "Test publisher", accessed_on: "unknown", version_or_date: "unknown", license_or_terms: "unknown", processing_level: "test-only", sha256: "0".repeat(64), url: null },
}));
const manifest = {
  schema_version: "1", exporter_version: "1", bundle_id: "test-only-story", evidence_state: "internal_descriptive_only",
  event: { event_id: STORY_EVENT_ID, origin_time_utc: "2011-03-11T05:46:24.120Z", latitude: 0, longitude: 0 },
  release: { release_id: "test", arrival_comparison_allowed: false, physical_arrival_records_released: 0, continuous_nctr_field: "blocked_no_proxy", allowed_uses: [], prohibited_uses: [] },
  default_state: { selectedStationId: "1617760", pinnedStationId: "saip", windowId: "common_day", productKey: "raw_value" },
  windows: [{ id: "common_day", label: "Test day", start_utc: "2011-03-11T00:00:00Z", end_utc_exclusive: "2011-03-12T00:00:00Z" }],
  stations, assets: [], geometry_path: "geometry.json", input_fingerprints: [], config_sha256: "0".repeat(64),
  accounting: { source_observation_count: 20, exported_observation_count: 20, station_count: 10, rejected_observation_count: 0 },
} satisfies DemoManifest;
// Stations spread 2,000 km apart on one line; the event sits west of them.
const geometry: DemoGeometry = { schema_version: "1", source_crs: "EPSG:4326", display_crs: "+proj=eqearth +lon_0=-160", coordinate_order: "x,y", central_meridian: -160,
  coastline: [[[0, 0], [1, 1]]], bounds: [-1e7, -1e7, 1e7, 1e7],
  points: [{ id: STORY_EVENT_ID, x: -6e6, y: 0 }, ...STATION_IDS.map((id, i) => ({ id, x: i * 2e6, y: 0 }))] };
const layers: StoryLayers = {
  manifest: {} as StoryLayers["manifest"],
  contours: [{ hours: 5, index: true, parts: [[[-1e6, -3e6], [-1e6, 3e6]]] }, { hours: 6, index: false, parts: [[[-5e5, -3e6], [-5e5, 3e6]]] }],
  coastline: { parts: [[[0, 0], [1000, 0], [0, 1000], [0, 0]]], closed: [true] },
};
function records(station: StationMetadata): StationRecords {
  const row = (at: string, raw: number) => ({ observation_id: at, source_id: "test-only", station_id: station.station_id, source_time: at, observed_at_utc: at,
    raw_value: raw, fitted_value: null, residual_value: null, units: "m", vertical_reference: "unknown", raw_status: "observed" as const,
    residual_status: "structurally_not_applicable" as const, grid_status: "on_grid" as const, qc_flags: {}, source_qc_status: "not_reported" as const });
  return { schema_version: "1", station_id: station.station_id, rows: [row("2011-03-11T03:00:00Z", 1), row("2011-03-11T20:00:00Z", 2)],
    support: [{ station_id: station.station_id, window_id: "common_day", start_utc: "2011-03-11T00:00:00Z", end_utc_exclusive: "2011-03-12T00:00:00Z", accepted_sample_n: 2,
      valid_sample_n: 2, source_blank_n: 0, product_valid_n: { raw_value: 2, residual_value: 0, fitted_value: 0 }, support_kind: "coastal_exact_grid", expected_n: 1440, cadence_seconds: 60,
      source_grid_anchor_utc: "2011-03-11T00:00:00Z", absent_n: 1438, off_grid_n: 0, off_grid_valid_n: 0, exact_valid_n: 2, sample_density_numerator_n: 2, sample_density_denominator_n: 1440,
      sample_density_percent: 0.14, supported_start_utc: "2011-03-11T00:00:00Z", supported_end_utc_exclusive: "2011-03-12T00:00:00Z", first_grid_utc: "2011-03-11T00:00:00Z",
      last_grid_utc: "2011-03-11T23:59:00Z", first_valid_raw_utc: "2011-03-11T03:00:00Z", last_valid_raw_utc: "2011-03-11T20:00:00Z", strict_numerator_n: 2, strict_denominator_n: 1440, strict_percent: 0.14 }],
    coverage_spans: [], gap_blocks: [] };
}
// The index entries the views get: the open event (its label, origin, magnitude and listed bundles) and the events the select offers.
const ref = (bundle_id: string) => ({ bundle_id, manifest_sha256: "0".repeat(64), manifest_bytes: 1 });
export const tohoku: EventEntry = { event_id: STORY_EVENT_ID, label: "Tōhoku, Japan", origin_time_utc: "2011-03-11T05:46:24.120Z", latitude: 0, longitude: 0,
  magnitude: 9.1, magnitude_type: "mww", records: ref("test-only-story"), layers: ref("test-only-layers"), arrivals: null };
const illapel: EventEntry = { event_id: "us20003k7a", label: "Illapel, Chile", origin_time_utc: "2015-09-16T22:54:32.860Z", latitude: 0, longitude: 0,
  magnitude: 8.3, magnitude_type: "mww", records: ref("test-only-illapel"), layers: ref("test-only-illapel-layers"), arrivals: null };
const ready = (id: string): StationSelection => { const station = stations.find(s => s.station_id === id)!; return { station, status: "ready", records: records(station), error: null }; };
const noop = () => undefined;
export function input({ lensOverOcean = false, t = 7.5, compare = false, step = "explore" as StoryParams["step"], size = undefined as { w: number; h: number } | undefined,
  from = null as StoryParams["from"], issues = [] as string[], pinned = "saip" as string | null, at = null as StoryParams["at"],
  z = 1, view = "story" as DemoState["view"] } = {}): StoryViewProps {
  return {
    manifest, geometry, geometryError: null, layers, layersError: null, layersPending: null, onRetryLayers: noop,
    state: { view, selectedStationId: "1617760", pinnedStationId: pinned, windowId: "common_day", productKey: "raw_value" },
    selected: ready("1617760"), pinned: pinned ? ready(pinned) : null, onOpenEvidence: noop, onRetryStation: noop, onRetryGeometry: noop,
    params: { t, compare, step, at: at ?? (lensOverOcean ? [-3000, 9000] : null), z, from }, onNav: noop, restoreKey: 0,
    evidenceOpen: false, issues, onDismissIssues: noop, onState: noop, initialSize: size, entry: tohoku, events: [tohoku, illapel], onEvent: noop, onAllEvents: noop,
  };
}
// A hook-free page: walk its elements to press its buttons (no DOM needed).
const tree = (node: ReactNode): ReactElement<{ children?: ReactNode; onClick?: () => void }>[] => Array.isArray(node) ? node.flatMap(tree)
  : !isValidElement<{ children?: ReactNode; onClick?: () => void }>(node) ? [] : [node, ...(typeof node.type === "function"
    ? tree((node.type as (p: unknown) => ReactNode)(node.props)) : []), ...tree(node.props.children)];
const stationRegion = (html: string, name: string) => {
  const start = html.indexOf(`aria-label="Station ${name}"`);
  if (start < 0) return "";
  return html.slice(start).split(/<section [^>]*aria-label="(?:Station B:|How to read this)/, 1)[0];
};

describe("story view — stage, lens and arms", () => {
  it("renders the published-estimate caveat and an honest open-ocean state", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ lensOverOcean: true })}/>);
    expect(html).toContain("NOAA/NCEI published travel-time estimates");
    expect(html).toContain("No station record here");
    expect(html).toContain("Open Pacific");
    expect(html).not.toMatch(/arrival time:|arrived at|warning time:/i);
  });
  it("names the station under the lens and marks the clock on its record", () => {
    const html = renderToStaticMarkup(<StoryView {...input()}/>);
    expect(html).toContain("Test station 1617760");
    expect(html).toContain("clock-cursor");
    expect(html).toContain("no time is picked from the record");
  });
  it("keeps records and the map when the contour layer fails", () => {
    const html = renderToStaticMarkup(<StoryView {...input()} layers={null} layersError="asset hash mismatch"/>);
    expect(html).toContain("Published contour layer unavailable");
    expect(html).toContain("Test station 1617760");
    expect(html).not.toContain("story-contour");
  });
});

describe("story view — clock, legend and compare", () => {
  it("does not draw sample-count bars or a busiest hour for a station with no covered hour", () => {
    const props = { t: 0, entry: tohoku, stationName: "Test harbour", head: false, alert: null, children: null };
    for (const counts of [null, Array<null>(30).fill(null)]) {
      const markup = renderToStaticMarkup(<ClockColumn {...props} counts={counts}/>);
      expect(markup).toContain("Sample counts unavailable");
      expect(markup).not.toContain("busiest hour");
      expect(markup).not.toContain('aria-label="Samples per hour');
    }
    const observedZero = renderToStaticMarkup(<ClockColumn {...props} counts={[0, ...Array<null>(29).fill(null)]}/>);
    expect(observedZero).toContain("busiest hour: 0");
    expect(observedZero).toContain("dashed: hour not fully covered by the selected window");
    const named = renderToStaticMarkup(<ClockColumn {...props} stationName="San Francisco, CA, US" counts={Array(30).fill(1)}/>);
    expect(named).toContain("Samples per hour in San Francisco&#x27;s record");
    expect(named).not.toContain("US&#x27;s record");
  });
  it("shows the clock reading, its UTC day and the colour legend", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ t: 7.5 })}/>);
    expect(html).toContain("+7 h 30 min");
    expect(html).toContain("13:16 UTC");
    expect(html).toContain("Friday 11 March 2011");
    expect(html).toContain(": not wave height, not a reported time, and not when a warning was issued.");
    expect(html).toContain("Samples per hour in Test station 1617760");
  });
  it("keeps waveform, coverage and sources together for each station in A then B order", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ compare: true })}/>);
    expect(html.includes('aria-label="Selected: Test station 1617760"')).toBe(true);
    expect(html.includes('aria-label="Pinned reference: Test station saip"')).toBe(true);
    expect(html.includes('id="story-lens-b"')).toBe(true);
    expect(html.match(/aria-label="Pinned reference B"/g)).toHaveLength(1);
    expect(html.includes(">Take the tour<")).toBe(true);
    expect(html.includes(">Station lens<")).toBe(false);
    const a = stationRegion(html, "A: Test station 1617760");
    const b = stationRegion(html, "B: Test station saip");
    expect(html.indexOf('aria-label="Station A:')).toBeGreaterThan(-1);
    expect(html.indexOf('aria-label="Station B:')).toBeGreaterThan(html.indexOf('aria-label="Station A:'));
    for (const card of [a, b]) {
      expect(card).toContain('class="record-chart"');
      expect(card).toContain('class="support-view support-view--compact"');
      expect(card).toContain('Rows &amp; sources');
    }
    expect(html).toContain("heights stay station-local");
    expect(html).toContain("B · Zoomed inset");
    expect((html.match(/class="clock-cursor"/g) ?? []).length).toBeGreaterThanOrEqual(4);
  });
  it("keeps the open-water point and B's record when A has no station", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ compare: true, lensOverOcean: true })}/>);
    const a = stationRegion(html, "A: Open Pacific");
    const b = stationRegion(html, "B: Test station saip");
    expect(a).toContain("No instrument measured this water");
    expect(a).toContain("Published clock here");
    expect(a).not.toContain("Rows &amp; sources");
    expect(b).toContain('class="record-chart"');
    expect(b).toContain("Rows &amp; sources");
    expect(html).toContain("NOAA/NCEI published travel-time estimates");
  });
  it("renders retry for failed B and does not offer sources until B is ready", () => {
    const props = input({ compare: true });
    const html = renderToStaticMarkup(<StoryView {...props} pinned={{ station: ready("saip").station, status: "error", records: null, error: "B record unavailable" }}/>);
    const b = stationRegion(html, "B: Test station saip");
    expect(b).toContain("B record unavailable");
    expect(b).toContain("Retry Test station saip");
    expect(b).toMatch(/<button[^>]*disabled[^>]*>Rows &amp; sources<\/button>/);
  });
  it("offers a native swap button only in B's card, separately from its evidence", () => {
    const props = input({ compare: true });
    const html = renderToStaticMarkup(<StoryView {...props}/>);
    expect(stationRegion(html, "A: Test station 1617760")).not.toContain("Make primary");
    const b = stationRegion(html, "B: Test station saip");
    expect(b).toMatch(/<button[^>]*aria-label="Make Test station saip primary"[^>]*>Make primary<\/button>/);
    expect(b).toMatch(/<button[^>]*>Rows &amp; sources<\/button>/);
    expect(renderToStaticMarkup(<StoryView {...input()}/>)).not.toContain("Make primary");
    expect(renderToStaticMarkup(<StoryView {...props} geometry={null}/>)).not.toContain("Make primary");
    expect(renderToStaticMarkup(<StoryView {...input({ compare: true, pinned: null })}/>)).not.toContain("Make primary");
  });
  it("anchors B when only its displayed aperture fits under the map's top edge", () => {
    const props = input({ compare: true, size: { w: 1440, h: 900 } });
    const points = geometry.points.map(p => p.id === "saip" ? { ...p, x: -3_500_000, y: 3_480_000 } : p);
    const html = renderToStaticMarkup(<StoryView {...props} geometry={{ ...geometry, points }}/>);
    expect(html).not.toContain("B · Zoomed inset");
  });
  it("centers lens B on the projected station when its full aperture fits", () => {
    const props = input({ compare: true, size: { w: 1440, h: 900 } });
    const points = geometry.points.map(p => p.id === "saip" ? { ...p, x: -3_500_000, y: 2_800_000 } : p);
    const html = renderToStaticMarkup(<StoryView {...props} geometry={{ ...geometry, points }}/>);
    const [, x, y] = html.match(/id="story-lens-b"><circle cx="([^"]+)" cy="([^"]+)"/) ?? [];
    // The 900px viewport fits the 10.9 Mm map height; station A is at (870, 360).
    expect(Number(x)).toBeCloseTo(581.01);
    expect(Number(y)).toBeCloseTo(128.81);
    expect(html).not.toContain("B · Zoomed inset");
    expect(html).not.toContain('class="story-lead-b"');
  });
  it("signals that an off-screen station is an inset, without drawing a false map pin on the edge", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ compare: true, size: { w: 1440, h: 900 } })}/>);
    expect(html).toContain("B · Zoomed inset");
    expect(html).toContain("Station B is off-screen");
    expect(html).toContain('class="story-lead-b-arrow"');
    expect(html).not.toContain('class="story-lead-b"');
  });
  it("links the inset to the exact visible station when its aperture would clip the map", () => {
    const props = input({ compare: true, size: { w: 1440, h: 900 } });
    const points = geometry.points.map(p => p.id === "saip" ? { ...p, x: -3_500_000, y: 4_000_000 } : p);
    const html = renderToStaticMarkup(<StoryView {...props} geometry={{ ...geometry, points }}/>);
    const [, x, y] = html.match(/class="story-lead-b" d="[^"]+L([^ ]+) ([^"]+)"/) ?? [];
    expect(Number(x)).toBeCloseTo(581.01);
    expect(Number(y)).toBeCloseTo(29.72);
    expect(html).toContain("B · Zoomed inset");
    expect(html).not.toContain('class="story-lead-b-arrow"');
  });
  it("disables the clock without the contour layer", () => {
    const html = renderToStaticMarkup(<StoryView {...input()} layers={null} layersError="missing"/>);
    expect(html).toMatch(/<button[^>]*class="story-play"[^>]*disabled/);
  });
  it("keys the colour with the contour line and its ramp, and the samples strip with its own key (L16)", () => {
    for (const size of [{ w: 1440, h: 900 }, { w: 390, h: 844 }]) {
      const html = renderToStaticMarkup(<StoryView {...input({ size })}/>);
      // The colour key follows the contour map's line, using its own blue ramp; the strip's key follows the strip.
      expect(html).toMatch(/one line per hour after the [^<]* origin\.<\/p><p class="story-legend"><span class="story-ramp"[^>]*><\/span><b>Estimated travel time<\/b>/);
      expect(html).toMatch(/<svg class="story-strip"((?!<\/svg>).)*<\/svg><p class="story-legend">Bar height: samples per hour · dashed: hour not fully covered by the selected window · white line: the clock<\/p>/);
      expect(html.indexOf("Estimated travel time")).toBeLessThan(html.indexOf('class="story-strip"'));
    }
    // Over open ocean the strip shows published hours, not samples: no samples key.
    expect(renderToStaticMarkup(<StoryView {...input({ lensOverOcean: true })}/>)).not.toContain("Bar height");
  });
  it("ends the strip's 30 h tick at its right edge, so the 12 px label is never cut (L07)", () => {
    expect(renderToStaticMarkup(<StoryView {...input()}/>)).toMatch(/<text x="252" y="56" text-anchor="end" class="story-strip__tick">30 h<\/text>/);
  });
});

describe("story view — guided steps and narrow layout", () => {
  it("opens a step with its counter, title, Back and Next", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ step: 1, t: 0, lensOverOcean: true })}/>);
    expect(html).toContain("2 of 10");   // step 0 (All events) is the first of ten
    expect(html).toContain("05:46 UTC, 11 March 2011");
    expect(html).toMatch(/<button[^>]*aria-disabled="false"[^>]*>Back</);   // Back from step 1 leads to step 0
    expect(html).toMatch(/>Next</);
    expect(html).toContain("Skip to free exploration");
    expect(html).not.toContain("Stations and record controls");
  });
  it("offers station controls and an optional tour", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ step: "explore" })}/>);
    expect(html).toContain("Stations and record controls");
    expect(html).toContain("Take the tour");
  });
  it("guides only the story's own event: any other event opens in free exploration, without step checks", () => {
    const base = input({ step: 4 }), other = { ...manifest, event: { ...manifest.event, event_id: "other-event" },
      stations: stations.filter(s => s.station_id !== "21418") };
    const props = { ...base, manifest: other, geometry: { ...geometry, points: geometry.points.map(p => p.id === STORY_EVENT_ID ? { ...p, id: "other-event" } : p) } };
    const html = renderToStaticMarkup(<StoryView {...props}/>);
    expect(html).not.toContain("5 of 10"); expect(html).not.toContain("Back to the guided story"); expect(html).not.toContain("unknown station");
    expect(html).toContain("Stations and record controls");
    expect(renderToStaticMarkup(<StoryView {...base}/>)).toContain("5 of 10");
  });
  it("parses a step link as free exploration for an unguided event", () => {
    expect(parseStoryParams("?step=explore&from=3", "other-event")).toEqual({ params: { t: 0, compare: false, step: "explore", at: null, z: 1, from: null }, issues: [] });
    expect(parseStoryParams("", "other-event").params.step).toBe("explore");
    expect(parseStoryParams("?step=explore&t=3&cmp=1", "other-event").params).toMatchObject({ step: "explore", t: 3, compare: true });
    expect(parseStoryParams("?step=4").params).toMatchObject({ step: 4, t: 7.5 });
  });
  it("says plainly when the screen has moved away from the step's scene, beside Return to this step, and not on entry or after Return (L15)", () => {
    const AWAY = "You have moved away from this step&#x27;s scene.";
    const panel = (p: Partial<Parameters<typeof input>[0]>) => { const html = renderToStaticMarkup(<StoryView {...input(p)}/>);
      return html.slice(html.indexOf('class="story-step"'), html.indexOf("Skip to free exploration")); };
    // Entered as authored: step 1 on the epicentre at 0 h, step 4 on Hilo at 7.5 h, step 5 comparing Hilo with Saipan.
    for (const p of [{ step: 1 as const, t: 0 }, { step: 4 as const, t: 7.5 }, { step: 5 as const, t: 7.5, compare: true }]) expect(panel(p)).not.toContain(AWAY);
    // Station lens picked Valparaíso as A (its lens point rides along in the URL), then the reader switched to Story on step 1.
    const moved = panel({ step: 1, t: 0, at: [18000, 0] });
    expect(moved).toMatch(new RegExp(`<p class="story-small">${AWAY}</p><p class="story-step__links"><button[^>]*>Return to this step</button>`));
    for (const p of [{ step: 1 as const, t: 3 }, { step: 4 as const, t: 7.5, compare: true }, { step: 5 as const, t: 7.5, compare: false }])
      expect(panel(p), JSON.stringify(p)).toContain(AWAY);
    // Return to this step restores the authored scene: the line goes.
    const back = reduce({ t: 0, compare: false, step: 1, at: [18000, 0], z: 1, from: null, a: "valp", b: "saip" }, { type: "returnToStep" },
      { motionOK: true, stationIds: STATION_IDS });
    expect(panel({ step: 1, t: back.nav.t, at: back.nav.at, compare: back.nav.compare })).not.toContain(AWAY);
  });
  it("leads on from step 6 with Next (step 7 is Reported times)", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ step: 6, t: 12, lensOverOcean: true })}/>);
    expect(html).toContain("7 of 10");
    expect(html).toMatch(/>Next</);
    expect(html).not.toContain(">Take the tour<");
  });
  it("shows a step carried in from another view (step 7, from Reported times) as free exploration with the way back to it", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ step: 7, t: 30 })}/>);
    expect(html).not.toContain("8 of 10");
    expect(html).toContain(">Back to the guided story (step 8)</button>");
  });
  it("moves controls and evidence into a bottom sheet on a phone, without tilt or arm leaders", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ step: 4, size: { w: 390, h: 844 } })}/>);
    expect(html).toContain("story--narrow");
    expect(html).toContain("story-sheet story-sheet--narrow");
    expect(html).toContain("Next station");
    expect(html).toContain("5 of 10");
    expect(html).toContain('<g class="story-leads" aria-hidden="true"></g>');
  });
  it("wires the wide layout into the stage: lens cards, scale, capped arms and lens leads", () => {
    const lens = renderToStaticMarkup(<StoryView {...input({ view: "story", size: { w: 1440, h: 900 } })}/>);
    expect(lens.match(/width:402px/g)).toHaveLength(2);         // Station lens cards widen into the room at 1440
    expect(lens.match(/<g class="story-leads"[^>]*>(.*?)<\/g>/)?.[1].match(/<line /g)).toHaveLength(3);
    expect(renderToStaticMarkup(<StoryView {...input({ size: { w: 1920, h: 1080 } })}/>)).toContain("--ui:1.25");
    const short = renderToStaticMarkup(<StoryView {...input({ size: { w: 1280, h: 700 } })}/>);
    expect(short.match(/max-height:338px/g)).toHaveLength(2);    // side arms stop above the zoom buttons, then scroll
    expect(short).toContain("max-height:130px");                 // the read arm stops above the clock bar
  });
  it("keeps view navigation separate from phone scene navigation without duplicating the switch", () => {
    for (const step of [4, "explore"] as const) for (const size of [{ w: 390, h: 844 }, { w: 667, h: 375 }]) {
      const html = renderToStaticMarkup(<StoryView {...input({ step, size })}/>), label = `${step} ${size.w}×${size.h}`;
      const at = (s: string) => { const i = html.indexOf(s); expect(i, `${label}: ${s}`).toBeGreaterThan(-1); return i; };
      const order = ['class="story-sheet__top"', "<h1", 'class="story-sheet__handle"', ...(step === 4
        ? ['class="story-step"', '>Next</button>', 'class="story-step__body"', 'class="story-views"']
        : ['class="story-views"', 'class="story-panel story-clockbar"'])];
      expect(order.map(at), label).toEqual([...order.map(at)].sort((x, y) => x - y));
      expect(html.match(/class="story-views"/g), label).toHaveLength(1);
      expect(html, label).toContain('<option value="official20110311054624120_30" selected="">');   // the event select stays, in the panel below
    }
    // The wide stage keeps the switch in its top-right panel.
    const wide = renderToStaticMarkup(<StoryView {...input({ size: { w: 1440, h: 900 } })}/>);
    expect(wide.indexOf('class="story-views"')).toBeGreaterThan(wide.indexOf('class="story-panel story-compare"'));
  });
  it("keeps the interpretation panel connected to A without adding a second, misleading leader for B", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ step: 5, compare: true, t: 7.5, size: { w: 1440, h: 900 } })}/>);
    expect(html).toContain('aria-label="How to read this"');
    expect(html).toContain('aria-label="Station A: Test station 1617760"');
    expect(html).toContain('aria-label="Station B: Test station saip"');
    expect(html.match(/<g class="story-leads"[^>]*>(.*?)<\/g>/)?.[1].match(/<line /g)).toHaveLength(2);
  });
  it("opens the sheet on the page title, once, before the step or the clock", () => {
    for (const step of [4, "explore"] as const) {
      const html = renderToStaticMarkup(<StoryView {...input({ step, size: { w: 390, h: 844 } })}/>);
      const sheet = html.slice(html.indexOf("story-sheet story-sheet--narrow"));
      expect(html.match(/<h1/g)).toHaveLength(1);
      expect(sheet.indexOf("<h1")).toBeGreaterThan(-1);
      expect(sheet.indexOf("<h1")).toBeLessThan(sheet.indexOf(step === 4 ? "5 of 10" : "story-clockbar"));
    }
  });
});

describe("story view — reduced motion", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("replaces animated play with a one-hour step and never tilts", () => {
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("prefers-reduced-motion"), media: query }));
    const html = renderToStaticMarkup(<StoryView {...input()}/>);
    expect(html).toContain('aria-label="Step the published clock forward one hour"');
    expect(html).toContain(">+1 h<");
    expect(html).not.toContain("story--cine");
  });
});

describe("story view — exits, cancels and repairs", () => {
  it("offers Rows & sources for a station record, not over open ocean", () => {
    expect(renderToStaticMarkup(<StoryView {...input()}/>)).toContain("Rows &amp; sources");
    expect(renderToStaticMarkup(<StoryView {...input({ lensOverOcean: true })}/>)).not.toContain("Rows &amp; sources");
  });
  it("distinguishes adding or removing lens B from the Compare view, and never offers A as B", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ compare: true })}/>);
    expect(html).toContain(">Remove lens B<");
    expect(html).toContain(">Compare<");
    expect(html.split('aria-label="Pinned reference B"')[1].split("</select>")[0]).not.toMatch(/<option value="1617760"/);
    const noB = renderToStaticMarkup(<StoryView {...input({ pinned: null })}/>);
    expect(noB).toContain("Choose B…");
    expect(noB).toContain(">Add lens B<");
  });
  it("lets the reader leave the story view and resume the step they left", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ step: "explore", from: 4 })}/>);
    expect(html).toContain(">Compare<");
    expect(html).toContain(">Map<");
    expect(html).toContain("Back to the guided story (step 5)");   // step 4 is the fifth of ten
  });
  it("the lens subject depends on the lens point and zoom, not the screen size", () => {
    // 600 km from the second station: a phone lens shows more map but must not capture more.
    for (const size of [{ w: 390, h: 844 }, { w: 667, h: 375 }, { w: 1440, h: 900 }])
      expect(renderToStaticMarkup(<StoryView {...input({ at: [2600, 0], size })}/>)).toContain('story-lens-title__name">Open Pacific<');
  });
  it("zoomed out, the lens still names the same subject on every screen", () => {
    // 550 km from the second station: zoomed out to 0.6 the capture must not grow past 400 km, nor depend on clamping.
    for (const size of [{ w: 390, h: 844 }, { w: 1440, h: 900 }])
      expect(renderToStaticMarkup(<StoryView {...input({ at: [2550, 0], z: 0.6, size })}/>)).toContain('story-lens-title__name">Open Pacific<');
  });
  it("under reduced motion a play step offers its end instead of hiding the control", () => {
    vi.stubGlobal("matchMedia", (q: string) => ({ matches: q.includes("reduce"), media: q, addEventListener: noop, removeEventListener: noop }));
    try {
      const html = renderToStaticMarkup(<StoryView {...input({ step: 2, t: 0, lensOverOcean: true })}/>);
      expect(html).not.toContain("▶ Play this step");
      expect(html).toContain("Show this step at +8 h");
    } finally { vi.unstubAllGlobals(); }
  });
  it("an Explore link without a lens point keeps the lens where the story left it", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ step: "explore", from: 3 })}/>);
    expect(html).toContain('story-lens-title__name">Test station 21418<');
  });
  it("shows a dismissible note when the link was repaired", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ issues: ["Zoom limited to 0.25–20."] })}/>);
    expect(html).toContain("This link was repaired");
    expect(html).toContain("Zoom limited to 0.25–20.");
    expect(html).toMatch(/>Dismiss</);
  });
  it("offers Play this step on step 2 only before it has run", () => {
    expect(renderToStaticMarkup(<StoryView {...input({ step: 2, t: 0, lensOverOcean: true })}/>)).toContain("▶ Play this step");
    expect(renderToStaticMarkup(<StoryView {...input({ step: 2, t: 8, lensOverOcean: true })}/>)).not.toContain("▶ Play this step");
  });
  it("offers visible zoom and reset controls for touch and mouse readers", () => {
    const html = renderToStaticMarkup(<StoryView {...input()}/>);
    for (const label of ["Zoom in", "Zoom out", "Reset view"]) expect(html).toContain(`aria-label="${label}"`);
  });
  it("disables the one-hour step at the end of the clock", () => {
    const bar = (t: number) => renderToStaticMarkup(<ClockBar t={t} playing={false} disabled={false} originUtc="2011-03-11T05:46:24.120Z" reduced
      onToggle={noop} onSeek={noop}/>);
    expect(bar(30)).toMatch(/<button[^>]*disabled=""[^>]*>\+1 h</);
    expect(bar(29)).not.toMatch(/<button[^>]*disabled=""[^>]*>\+1 h</);
  });
  it("offers replay at the end of the published clock", () => {
    const bar = renderToStaticMarkup(<ClockBar t={30} playing={false} disabled={false} originUtc="2011-03-11T05:46:24.120Z"
      reduced={false} contours onToggle={noop} onSeek={noop}/>);
    expect(bar).toContain('aria-label="Replay the published clock"');
  });
  it("announces the correct UTC date when seeking through midnight", () => {
    const bar = renderToStaticMarkup(<ClockBar t={2} playing={false} disabled={false} originUtc="2015-09-16T22:54:32.860Z" reduced={false}
      onToggle={noop} onSeek={noop}/>);
    expect(bar).toMatch(/aria-valuetext="[^"]*00:54 UTC[^"]*17 September 2015"/);
  });
  it("says when the contour layer is loading or retrying", () => {
    expect(renderToStaticMarkup(<StoryView {...input()} layers={null} layersPending="loading"/>)).toContain("Loading the published contour layer…");
    expect(renderToStaticMarkup(<StoryView {...input()} layers={null} layersPending="retrying"/>)).toContain("Retrying the published contour layer…");
  });
  it("does not narrate every render: the live region starts empty", () => {
    const html = renderToStaticMarkup(<StoryView {...input()}/>);
    expect(html).toMatch(/<p class="story-sr" aria-live="polite"><\/p>/);
  });
  it("keeps Back focusable on the first step (step 0, on All events) instead of disabling it", () => {
    const html = renderToStaticMarkup(<StepPanel step={STEPS[0]} body="" onNav={noop}/>);
    expect(html).toMatch(/<button type="button" aria-disabled="true">Back</);
  });
});

describe("map labels around the lens", () => {
  it("drop the origin label when the lens sits on the epicentre (its title names it)", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ step: 1, t: 0, at: [-6000, 0] })}/>);
    expect(html).toContain('story-lens-title__name">Tōhoku epicentre<');
    expect(html).not.toContain("Tōhoku origin · 05:46 UTC");
  });
});

describe("Explore — cards on the map", () => {
  const lens = (extra: Parameters<typeof input>[0] = {}) => input({ compare: true, t: 7.5, ...extra });
  // The arms hold compact cards (L11): the full detail sits in each card's disclosure.
  const common = (props: StoryViewProps) => ({ windowId: props.state.windowId, productKey: props.state.productKey, onOpenEvidence: noop,
    onRetryStation: noop, cursorMs: Date.parse(props.manifest.event.origin_time_utc) + 7.5 * 3_600_000, compact: true });
  it("shows A's and B's compact cards on the shared clock", () => {
    const props = lens(), html = renderToStaticMarkup(<StoryView {...props}/>);
    expect(html).toContain(renderToStaticMarkup(<StationCard selection={props.selected!} role="selected" {...common(props)}/>));
    expect(html).toContain(renderToStaticMarkup(<StationCard selection={props.pinned!} role="pinned" onSwap={noop} {...common(props)}/>));
  });
  it("opens the phone sheet on the clock and A's compact record, before the column and the station tools (L03)", () => {
    for (const size of [{ w: 390, h: 844 }, { w: 667, h: 375 }]) {
      const html = renderToStaticMarkup(<StoryView {...lens({ size })}/>), sheet = html.slice(html.indexOf("story-sheet story-sheet--"));
      const at = (s: string) => { const i = sheet.indexOf(s); expect(i, s).toBeGreaterThan(-1); return i; };
      const order = ['class="story-panel story-clockbar"', 'aria-label="Selected: Test station 1617760"', 'class="record-chart"',
        'aria-label="Pinned reference: Test station saip"', 'class="story-strip"', 'aria-label="Stations and record controls"'];
      expect(order.map(at), `${size.w}×${size.h}`).toEqual([...order.map(at)].sort((x, y) => x - y));
    }
  });
  it("clears B without substitution: one chart, one support, and no B aperture", () => {
    const html = renderToStaticMarkup(<StoryView {...lens({ pinned: null })}/>);
    expect(html).not.toContain('id="story-lens-b"');
    expect(html.match(/class="record-chart"/g)).toHaveLength(1);
    expect(html.match(/class="support-view support-view--compact"/g)).toHaveLength(1);
  });
  it("has station tools and the view switch, and none of the guided story's controls", () => {
    const html = renderToStaticMarkup(<StoryView {...lens()}/>);
    for (const text of ["Previous station target", "Pinned reference B", "UTC window"]) expect(html).toContain(text);
    expect(html).toMatch(/aria-pressed="true">Map</);
    for (const text of [" of 10<", "Skip to free exploration", "Back to the guided story", "Play this step"]) expect(html).not.toContain(text);
  });
  it("never shows the last station record under an open-ocean lens", () => {
    const html = renderToStaticMarkup(<StoryView {...lens({ lensOverOcean: true })}/>);
    expect(html).toContain('story-lens-title__name">Open Pacific<');
    expect(html).not.toContain('aria-label="Selected: Test station 1617760"');
  });
  it("keeps a failed map recoverable, with a way to another view", () => {
    const html = renderToStaticMarkup(<StoryView {...lens()} geometry={null} geometryError="test locator mismatch"/>);
    for (const text of ["test locator mismatch", "Retry map", ">Compare<"]) expect(html).toContain(text);
  });
  it("never words a contour as an arrival", () => {
    expect(renderToStaticMarkup(<StoryView {...lens()}/>)).not.toMatch(/arrival time:|arrived at|warning time:/i);
  });
});

// The contract's synthetic example, unvalidated here: these tests check the wiring, arrivals.test.tsx the file.
const arrivals = JSON.parse(readFileSync(new URL("../../../../docs/data/examples/story-arrivals.example.json", import.meta.url), "utf8")) as StoryArrivals;
describe("story view — reported times", () => {
  it("draws the reported-times marks on the map and their key in the column, during the tour and free exploration", () => {
    for (const step of [4, "explore"] as const) {
      const html = renderToStaticMarkup(<StoryView {...input({ step })} arrivals={arrivals}/>), map = html.slice(html.indexOf('class="story-reports"'));
      expect(map.slice(0, map.indexOf("</g>")).match(/class="story-report /g), String(step)).toHaveLength(5);   // the key's glyphs are not map marks
      expect(html).toContain("NTWC published estimate");
    }
  });
  it("shows the event without marks and says the reported-times file was rejected", () => {
    const html = renderToStaticMarkup(<StoryView {...input()} arrivals="rejected"/>);
    expect(html).toContain("The reported-times file was rejected");
    expect(html).toContain("Test station 1617760");
    expect(html).not.toContain("story-report");
  });
  it("adds nothing about reported times while the file loads", () => {
    expect(renderToStaticMarkup(<StoryView {...input()} arrivals={null}/>)).not.toMatch(/story-report|story-key|reported-times/);
  });
  // The example's linked places, re-linked to the test stations: Example Harbor (NTWC) to A, Example Bay (NCEI, within 1 km) to B.
  const linked: StoryArrivals = { ...arrivals, places: arrivals.places.map((p, i) => i > 1 ? p
    : { ...p, record: { station_id: i ? "saip" : "1617760", link: i ? "within_1km" : "same_provider_id" } }) };
  const group = (name: string) => `role="group" aria-label="Reported times linked to ${name}"`;
  it("puts A's three-clocks strip in the record arm above its record, also while the record loads or after it failed", () => {
    const html = renderToStaticMarkup(<StoryView {...input()} arrivals={linked}/>);
    expect(html).toContain(group("Test station 1617760"));
    expect(html).toContain("NTWC: reported 15 min after the published estimate · this station&#x27;s record.");
    expect(html.indexOf(group("Test station 1617760"))).toBeLessThan(html.indexOf('class="record-chart"'));
    expect(html).not.toContain(group("Test station saip"));
    const station = ready("1617760").station;
    for (const selected of [{ station, status: "loading" as const, records: null, error: null }, { station, status: "error" as const, records: null, error: "test" }])
      expect(renderToStaticMarkup(<StoryView {...input()} selected={selected} arrivals={linked}/>)).toContain("NTWC: reported 15 min after the published estimate · this station&#x27;s record.");
    expect(renderToStaticMarkup(<StoryView {...input({ lensOverOcean: true })} arrivals={linked}/>)).not.toContain("Reported times linked to");
  });
  it("in Compare leads each station's evidence with its own report lane before its waveform", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ compare: true })} arrivals={linked}/>);
    const a = html.indexOf(group("Test station 1617760"));
    const b = html.indexOf(group("Test station saip"));
    const charts = [...html.matchAll(/class="record-chart"/g)].map(match => match.index);
    expect(a).toBeGreaterThan(-1);
    expect(charts).toHaveLength(2);
    expect(a).toBeLessThan(charts[0]);
    expect(charts[0]).toBeLessThan(b);
    expect(b).toBeLessThan(charts[1]);
    expect(html.slice(a, charts[1])).toContain("1,113.2 km in a straight line from the epicentre");
    expect(html.slice(b)).toContain("1,565.1 km in a straight line from the epicentre");
    expect(html).toContain("record from a station within 1 km, not verified as the same instrument.");
  });
  it("gives each Station lens card its own station's strip", () => {
    const html = renderToStaticMarkup(<StoryView {...input({ compare: true })} arrivals={linked}/>);
    for (const name of ["Test station 1617760", "Test station saip"]) expect(html).toContain(group(name));
  });
});

describe("Reported times (?view=times) — every listed report on the shared clock", () => {
  it("keeps the guided scene actions ahead of the view and event controls without losing the report explanation", () => {
    const html = renderToStaticMarkup(<ArrivalsView {...input({ view: "times", step: 7, t: 30 })} arrivals={arrivals}/>);
    expect(html.indexOf(">Next</button>")).toBeGreaterThan(html.indexOf("Tōhoku, station by station"));
    expect(html.indexOf(">Next</button>")).toBeLessThan(html.indexOf('aria-label="Views"'));
    expect(html).toContain("one-minute source resolution is not one-minute accuracy.");
  });
  const times = (extra: Parameters<typeof input>[0] = {}) => input({ view: "times", t: 7.5, ...extra });
  const visible = (html: string) => html.replace(/<[^>]*>/g, " ");
  it("lists the rows under the view switch, with the clock bar and its line at the clock", () => {
    const html = renderToStaticMarkup(<ArrivalsView {...times()} arrivals={arrivals}/>);
    expect(html).toContain('<main class="story story--paired story--ladder" aria-label="Reported times">');
    expect(html).toContain('<h1 class="story-title">Reported times</h1>');
    expect(html).toMatch(/aria-pressed="true">Reported times</);
    expect(html).toContain("2 estimate–reported pairs in the NTWC table");
    expect(html.match(/class="ladder-row"/g)).toHaveLength(5);
    expect(html).toContain('style="--clock:25%"');
    expect(html).toContain("story-clockbar");
    expect(visible(html)).not.toMatch(/arrival|measured|error|wrong|late|warning time/i);
  });
  it("steps the clock one hour under reduced motion, with no play control", () => {
    vi.stubGlobal("matchMedia", (q: string) => ({ matches: q.includes("reduce"), media: q, addEventListener: noop, removeEventListener: noop }));
    try {
      const html = renderToStaticMarkup(<ArrivalsView {...times()} arrivals={arrivals}/>);
      expect(html).toContain(">+1 h<"); expect(html).not.toMatch(/aria-label="Play /);
    } finally { vi.unstubAllGlobals(); }
  });
  it("sorts by the URL's order", () => {
    const html = renderToStaticMarkup(<ArrivalsView {...times()} state={{ ...times().state, sort: "distance" }} arrivals={arrivals}/>);
    expect(html.indexOf("<b>Example Point</b>")).toBeLessThan(html.indexOf("<b>Example Unplaced Town</b>"));
    expect(html).toMatch(/aria-pressed="true">Distance</);
  });
  it("says in one plain sentence when the file is loading, absent or rejected", () => {
    const say = (a: StoryViewProps["arrivals"]) => renderToStaticMarkup(<ArrivalsView {...times()} arrivals={a}/>);
    expect(say(undefined)).toContain('<p role="status" class="story-alert">Loading the reported-times file…</p>');
    expect(say(null)).toContain("This event has no reported-times file, so there are no published estimates or reported times to list.");
    expect(say("rejected")).toContain("The reported-times file was rejected, so no published estimates or reported times are shown.");
    for (const a of [undefined, null, "rejected" as const]) expect(say(a)).not.toContain("ladder-row");
  });
  it("keeps the URL repair note and disables the clock without the contour layer", () => {
    const html = renderToStaticMarkup(<ArrivalsView {...times({ issues: ["Invalid sort: reported time restored."] })} layers={null} arrivals={arrivals}/>);
    expect(html).toContain("Invalid sort: reported time restored.");
    expect(html).toMatch(/class="story-play" disabled=""/);
  });
});

describe("Paired — records first, on the shared clock", () => {
  const paired = (extra: Parameters<typeof input>[0] = {}) => input({ view: "paired", t: 7.5, ...extra });
  const cardOf = (props: StoryViewProps, role: "selected" | "pinned") => renderToStaticMarkup(<StationCard selection={role === "selected"
    ? props.selected! : props.pinned!} role={role} windowId={props.state.windowId} productKey={props.state.productKey} onOpenEvidence={noop}
    onRetryStation={noop} cursorMs={Date.parse(props.manifest.event.origin_time_utc) + 7.5 * 3_600_000}/>);
  it("shows A's and B's full cards on the shared clock", () => {
    const props = paired(), html = renderToStaticMarkup(<PairedView {...props}/>);
    expect(html).toContain(cardOf(props, "selected"));
    expect(html).toContain(cardOf(props, "pinned"));
  });
  it("opens a pinned pair as zoomed insets even without Story compare", () => {
    const html = renderToStaticMarkup(<PairedView {...paired()}/>);
    expect(html).toContain("Pacific overview");
    expect(html).toContain('aria-label="Zoom in"');
    expect(html).toContain('aria-label="Make Test station saip station A"');
    expect(html.match(/aria-label="Story clock"/g)).toHaveLength(1);
  });
  it("keeps the Pacific map picker available without a pinned station", () => {
    const html = renderToStaticMarkup(<PairedView {...paired({ pinned: null })}/>);
    expect(html.match(/class="paired-station[^"]*"/g)).toHaveLength(10);
    expect(html).toContain('aria-label="Selected A: Test station 1617760 (1617760)"');
    expect(html).not.toContain('aria-label="Zoom in"');
    expect(html).toContain('aria-label="Make Test station 21418 (21418) A"');
  });
  it("keeps the clock next to the map and the station picker in the same native disclosure with or without B", () => {
    for (const extra of [{}, { pinned: null }]) {
      const html = renderToStaticMarkup(<PairedView {...paired(extra)}/>);
      const controls = html.slice(html.indexOf('aria-label="Station map"'), html.indexOf('aria-label="Selected:'));
      expect(controls).toContain('aria-label="Story clock"');
      const summary = extra.pinned === null ? "Station settings / Pin B" : "Station &amp; record settings";
      expect(controls).toContain(`<summary>${summary}</summary>`);
      expect(controls).toMatch(/<details[^>]*><summary>[^<]*<\/summary>.*aria-label="Pinned reference B".*<\/details>/s);
      expect(html.match(/aria-label="Story clock"/g)).toHaveLength(1);
    }
  });
  it("keeps the records when the map fails, with Retry map", () => {
    const props = paired(), html = renderToStaticMarkup(<PairedView {...props} geometry={null} geometryError="test locator mismatch"/>);
    for (const text of [cardOf(props, "selected"), "test locator mismatch", "Retry map"]) expect(html).toContain(text);
  });
  it("keeps the records when the contour layer fails, with Retry contours and the clock disabled", () => {
    const props = paired(), html = renderToStaticMarkup(<PairedView {...props} layers={null} layersError="asset hash mismatch"/>);
    for (const text of [cardOf(props, "selected"), "Published contour layer unavailable", "Retry contours"]) expect(html).toContain(text);
    expect(html).toMatch(/class="story-play" disabled=""/);
  });
  it("shows the link repair note, clears B without substitution, and presses Compare", () => {
    const html = renderToStaticMarkup(<PairedView {...paired({ pinned: null, issues: ["Zoom limited to 0.25–20."] })}/>);
    for (const text of ["This link was repaired", renderToStaticMarkup(<NoReference/>)]) expect(html).toContain(text);
    expect(html.match(/class="record-chart"/g)).toHaveLength(1);
    expect(html).toMatch(/aria-pressed="true">Compare</);
  });
  it("steps the clock one hour under reduced motion", () => {
    vi.stubGlobal("matchMedia", (q: string) => ({ matches: q.includes("reduce"), media: q, addEventListener: noop, removeEventListener: noop }));
    try { expect(renderToStaticMarkup(<PairedView {...paired()}/>)).toContain("+1 h"); } finally { vi.unstubAllGlobals(); }
  });
  it("never words a contour as an arrival, and says the white line is the clock", () => {
    const html = renderToStaticMarkup(<PairedView {...paired()}/>);
    expect(html).not.toMatch(/arrival time:|arrived at|warning time:/i);
    expect(html).toContain("The white line on each record is the shared clock");
  });
});

describe("the event select — beside the view switch on the stage, in the page header elsewhere", () => {
  const select = (html: string) => html.match(/<label class="story-event"><span>Event<\/span><select aria-label="Event">(.*?)<\/select><\/label>/)?.[1] ?? null;
  it("shows the current event once, next to playback on mobile outside the tour", () => {
    for (const step of [4, "explore"] as const) for (const size of [{ w: 1440, h: 900 }, { w: 390, h: 844 }]) {
      const html = renderToStaticMarkup(<StoryView {...input({ step, size })}/>);
      expect(html.match(/aria-label="Event"/g)).toHaveLength(1);
      const inline = size.w === 390 && step === "explore";
      const panel = inline ? html.slice(html.indexOf("story-clockbar"), html.indexOf("story-sheet__nav")) : html.slice(html.indexOf("story-panel story-compare"));
      expect(select(panel), `${step} ${size.w}`).toContain('<option value="official20110311054624120_30" selected="">Tōhoku, Japan · 11 March 2011 · M9.1 · NOAA contours</option>');
      expect(panel.indexOf('class="story-event"')).toBeGreaterThan(panel.indexOf('class="story-views"'));
    }
  });
  it("gives the wide panel the room the layout sets, so the three views keep one row", () => {
    expect(renderToStaticMarkup(<StoryView {...input({ size: { w: 1440, h: 900 } })}/>)).toMatch(/class="story-panel story-compare"[^>]*style="width:348px"/);
  });
  it("sits in the page header beside the view switch in Paired and Reported times", () => {
    for (const html of [renderToStaticMarkup(<PairedView {...input({ view: "paired" })}/>), renderToStaticMarkup(<ArrivalsView {...input({ view: "times" })} arrivals={arrivals}/>)]) {
      const head = html.slice(html.indexOf('<header class="paired-head">'), html.indexOf("</header>"));
      expect(select(head)).toContain("Illapel, Chile · 16 September 2015 · M8.3");
      expect(head).toContain('class="story-views"');
    }
  });
  it("puts an All events button beside the event select in every view; it hands over the live screen", () => {
    const row = /<div class="story-event-row"><label class="story-event"><span>Event<\/span><select aria-label="Event">.*?<\/select><\/label><button type="button">All events<\/button><\/div>/;
    for (const step of [4, "explore"] as const) for (const size of [{ w: 1440, h: 900 }, { w: 390, h: 844 }])
      expect(renderToStaticMarkup(<StoryView {...input({ step, size })}/>), `${step} ${size.w}`).toMatch(row);
    expect(renderToStaticMarkup(<PairedView {...input({ view: "paired" })}/>)).toMatch(row);
    expect(renderToStaticMarkup(<ArrivalsView {...input({ view: "times" })} arrivals={arrivals}/>)).toMatch(row);
    const onAllEvents = vi.fn(), props = { ...input({ view: "paired", t: 4 }), onAllEvents };
    expect(renderToStaticMarkup(<NoRecordsPage {...props}/>)).toMatch(row);
    tree(NoRecordsPage(props)).find(n => n.type === "button" && n.props.children === "All events")!.props.onClick!();
    expect(onAllEvents.mock.calls.map(([live]) => [live.t, live.a, live.step])).toEqual([[4, "1617760", "explore"]]);
  });
});

describe("copy sweep v2 (STORYBOARD, 2026-11-14) in every view", () => {
  // The visible text: tags dropped, apostrophes unescaped.
  const text = (html: string) => html.replace(/<[^>]*>/g, "").replace(/&#x27;/g, "'");
  const CAVEAT_V2 = "Contours are NOAA/NCEI published travel-time estimates: hours after the earthquake, computed from a point at the epicentre (not the full "
    + "rupture), for the first wave only, with no wave height. A contour is not a time reported at any station, and not when a warning was issued.";
  it("words the record arm, the lens arm, the contour caveat, the column legend and the credits", () => {
    const record = text(renderToStaticMarkup(<StoryView {...input({ size: { w: 1440, h: 900 } })} arrivals={arrivals}/>));
    for (const s of ["The white line is the clock (13:16 UTC); no time is picked from the record.",
      "The published contours near Test station 1617760 are model estimates, not a time reported there.",
      "Estimated travel time: not wave height, not a reported time, and not when a warning was issued.",
      "computed by NCEI from a point at the epicentre (not the full rupture), for the first wave only, with no wave height.",
      "Reported times are what the sources reported, not validated arrival times; a difference does not say which side is off."]) expect(record).toContain(s);
    expect(text(renderToStaticMarkup(<StoryView {...input({ lensOverOcean: true })}/>))).toContain(CAVEAT_V2);
    const lens = text(renderToStaticMarkup(<StoryView {...input({ compare: true })}/>));
    expect(lens).toContain("The white line is the clock (13:16 UTC); no time is picked from the record.");
    expect(lens).toContain("model estimates, not times reported at either station.");
  });
  it("words the Paired header and footer", () => {
    const paired = text(renderToStaticMarkup(<PairedView {...input({ view: "paired" })}/>));
    expect(paired).toContain("Contours are NOAA/NCEI published travel-time estimates, not times reported at a station. The white line on each record is the "
      + "shared clock; no time is picked from the records.");
    expect(paired).toContain("No validated arrival times, no claim about when a warning was issued, and no continuous ocean field.");
  });
  it("words the load screen", () => {
    expect(text(renderToStaticMarkup(<DemoApp/>))).toContain("Descriptive records, not validated arrival times and not when a warning was issued.");
  });
  it("keeps none of the old strings", () => {
    const pages = [renderToStaticMarkup(<StoryView {...input()} arrivals={arrivals}/>), renderToStaticMarkup(<StoryView {...input({ lensOverOcean: true })}/>),
      renderToStaticMarkup(<StoryView {...input({ compare: true })}/>), renderToStaticMarkup(<PairedView {...input({ view: "paired" })}/>),
      renderToStaticMarkup(<DemoApp/>)].map(text).join(" ");
    for (const old of ["first arrival only", "not an arrival", "not its arrival", "not arrivals", "validated arrivals", "warning time"]) expect(pages).not.toContain(old);
  });
});

describe("copy from the index entry and the manifest — no Tōhoku literals outside its steps", () => {
  // The same test stations, opened as Illapel: its own origin and entry; nothing else changes.
  const ILLAPEL_ORIGIN = "2015-09-16T22:54:32.860Z";
  const asIllapel = (props: StoryViewProps): StoryViewProps => ({ ...props, entry: illapel,
    manifest: { ...manifest, event: { ...manifest.event, event_id: illapel.event_id, origin_time_utc: ILLAPEL_ORIGIN } },
    geometry: { ...geometry, points: geometry.points.map(p => p.id === STORY_EVENT_ID ? { ...p, id: illapel.event_id } : p) } });
  const views = (props: StoryViewProps) => [renderToStaticMarkup(<StoryView {...props}/>), renderToStaticMarkup(<StoryView {...props} params={{ ...props.params, compare: true }}/>),
    renderToStaticMarkup(<PairedView {...props}/>), renderToStaticMarkup(<ArrivalsView {...props} arrivals={arrivals}/>)];
  const visible = (html: string) => html.replace(/<option[^>]*>[^<]*<\/option>/g, "").replace(/<[^>]*>/g, " ");
  it("keeps Tōhoku's copy as it was", () => {
    const wide = input({ size: { w: 1440, h: 900 } }), html = renderToStaticMarkup(<StoryView {...wide}/>);
    expect(html).toContain("Tōhoku origin · 05:46 UTC");
    expect(html).toContain("NOAA/NCEI travel-time contours, one line per hour after the 05:46 UTC Tōhoku origin.");
    const origin = renderToStaticMarkup(<StoryView {...input({ step: 1, t: 0, at: [-6000, 0] })}/>);
    expect(origin).toContain('story-lens-title__name">Tōhoku epicentre<');
    expect(origin).toContain("USGS origin 05:46:24 UTC · M9.1 · the published clock starts here");
    for (const page of views(wide)) expect(page).toContain('<p class="story-kicker">Pacific · 11 March 2011</p>');
  });
  it("words Illapel from its own entry and origin, with no Tōhoku date, time or name", () => {
    const wide = asIllapel(input({ size: { w: 1440, h: 900 } })), html = renderToStaticMarkup(<StoryView {...wide}/>);
    expect(html).toContain("Illapel origin · 22:54 UTC");
    expect(html).toContain("NOAA/NCEI travel-time contours, one line per hour after the 22:54 UTC Illapel origin.");
    const origin = renderToStaticMarkup(<StoryView {...asIllapel(input({ at: [-6000, 0] }))}/>);
    expect(origin).toContain('story-lens-title__name">Illapel epicentre<');
    expect(origin).toContain("USGS origin 22:54:32 UTC · M8.3 · the published clock starts here");
    for (const page of views(wide)) {
      expect(page).toContain('<p class="story-kicker">Pacific · 16 September 2015</p>');
      expect(visible(page)).not.toMatch(/Tōhoku|11 March|05:46|2011(?!-03-1[12])/);   // the test stations' records keep their own 2011 dates
    }
  });
  it("counts the stations in the map's description instead of naming ten", () => {
    expect(renderToStaticMarkup(<StoryView {...input()}/>)).toContain("with 10 station records.");
  });
});

describe("an event with no published contours keeps the clock; a contour bundle that fails does not", () => {
  const none = (extra: Parameters<typeof input>[0] = {}): StoryViewProps => ({ ...input(extra), entry: { ...tohoku, layers: null }, layers: null,
    basemap: { ...layers.coastline, landScale: "110m" } });
  const playOff = /<button[^>]*class="story-play"[^>]*disabled/, sliderOff = /<input type="range"[^>]*disabled/;
  const NOTE = "Station reports only. No wave animation is available for this event.";
  it("plays and seeks with no contours listed, drops the contour source from the clock bar and says so calmly once", () => {
    for (const html of [renderToStaticMarkup(<StoryView {...none()}/>), renderToStaticMarkup(<StoryView {...none({ compare: true })}/>),
      renderToStaticMarkup(<PairedView {...none({ view: "paired" })}/>), renderToStaticMarkup(<ArrivalsView {...none({ view: "times" })} arrivals={arrivals}/>)]) {
      expect(html).not.toMatch(playOff); expect(html).not.toMatch(sliderOff);
      expect(html).toContain('aria-label="Play the clock"');
      expect(html).not.toContain("NOAA/NCEI published contours");
      expect(html.split(NOTE)).toHaveLength(2);
      expect(html).not.toMatch(/Published contour layer unavailable|Retry contours|Loading the published contour layer/);
    }
  });
  it("points reports readers to the independent simulation rather than saying no wave animation is available", () => {
    vi.stubGlobal("__LOCAL_SIMULATION_IDS__", [STORY_EVENT_ID]);
    try {
      for (const html of [renderToStaticMarkup(<StoryView {...none()} simulationMode={false}/>),
        renderToStaticMarkup(<ArrivalsView {...none({ view: "times" })} arrivals={arrivals}/>)]) {
        expect(html).toContain("The simulation on Map is separate from the station clock.");
        expect(html).not.toMatch(/No wave animation|No published travel-time contours/);
      }
    } finally { vi.unstubAllGlobals(); }
  });
  it("words the stage without contours: no published clock, contour line, legend or contour credit, and the 1:110m basemap", () => {
    const html = renderToStaticMarkup(<StoryView {...none({ size: { w: 1440, h: 900 } })}/>);
    for (const text of ["one line per hour", "Estimated travel time", "NOAA/NCEI travel-time contours:", "1:50m"]) expect(html).not.toContain(text);
    expect(html).toContain("Natural Earth 1:110m");
    const origin = renderToStaticMarkup(<StoryView {...none({ at: [-6000, 0] })}/>);
    expect(origin).toContain("USGS origin 05:46:24 UTC · M9.1<"); expect(origin).not.toMatch(/published clock|NOAA\/NCEI/);
    const ocean = renderToStaticMarkup(<StoryView {...none({ lensOverOcean: true })}/>);
    expect(ocean).not.toMatch(/NOAA\/NCEI published travel-time estimates|nearest published contour|Published clock here/);
    expect(ocean).toContain("no published contours for this event");
  });
  it("lights the reported marks as the clock passes them", () => {
    const lit = (t: number) => (renderToStaticMarkup(<StoryView {...none({ t })} arrivals={arrivals}/>).match(/story-report--on/g) ?? []).length;
    expect(lit(30)).toBeGreaterThan(lit(0));
  });
  it("keeps today's failed-layer state when a listed contour bundle fails: clock off, Retry contours", () => {
    const html = renderToStaticMarkup(<StoryView {...input()} layers={null} layersError="asset hash mismatch"/>);
    expect(html).toMatch(playOff); expect(html).toMatch(sliderOff);
    expect(html).toContain("Retry contours"); expect(html).not.toContain(NOTE);
    expect(renderToStaticMarkup(<StoryView {...input()} layers={null} layersPending="loading"/>)).toMatch(playOff);
  });
});

describe("an event with no records bundle opens on the stage", () => {
  const adak: EventEntry = { event_id: "usp0007jcu", label: "Adak, Alaska", origin_time_utc: "1996-06-10T04:03:35.480Z", latitude: 51.564, longitude: -177.632,
    magnitude: 7.9, magnitude_type: "mwc", records: null, layers: null, arrivals: null, x: -1376848, y: 6141947 };
  const none = noRecordsView(adak);
  const stage = (extra: Parameters<typeof input>[0] = {}): StoryViewProps => ({ ...input(extra), entry: adak, manifest: none, layers: null, selected: null, pinned: null,
    geometry: { points: [{ id: adak.event_id, x: adak.x!, y: adak.y! }], coastline: [] }, basemap: { parts: [[[0, 0], [1000, 0], [0, 1000], [0, 0]]], closed: [true] },
    state: { ...input(extra).state, ...none.default_state }, params: { ...input(extra).params, at: null }, arrivals, events: [adak, tohoku, illapel] });
  const NOTE = "No station time series are loaded for this event.";
  it("shows the basemap, the epicentre under the lens, the reported marks, the clock and the key, and says it has no records", () => {
    for (const size of [{ w: 1440, h: 900 }, { w: 390, h: 844 }]) {
      const html = renderToStaticMarkup(<StoryView {...stage({ size, t: 30 })}/>), map = html.slice(html.indexOf('class="story-reports"'));
      expect(html).toContain('story-lens-title__name">Adak epicentre<');
      expect(html).toContain("USGS origin 04:03:35 UTC · M7.9<");
      const [x, y] = html.match(/<path d="M([\d.-]+) ([\d.-]+)L[^"]*" class="story-epicentre"/)!.slice(1).map(Number);   // the map's star, on screen
      expect(x).toBeGreaterThan(0); expect(x).toBeLessThan(size.w); expect(y).toBeGreaterThan(0); expect(y).toBeLessThan(size.h);
      expect(html).toContain(NOTE);
      expect(map.slice(0, map.indexOf("</g>")).match(/class="story-report [^"]*story-report--on"/g)).toHaveLength(5);
      expect(html).toContain("2 estimate–reported pairs in the NTWC table");
      expect(html).toContain('class="story-land" d="M0 0L1000 0L0 1000L0 0Z"');
      expect(html).not.toMatch(/<button[^>]*class="story-play"[^>]*disabled/);
      for (const text of ["Add lens B", "Choose B", "Stations and record controls", "Previous station", "Rows &amp; sources", "Back to the guided story"]) expect(html).not.toContain(text);
      expect(html).toContain("with no station records.");
    }
  });
  it("lists every report in Reported times, as for any event", () => {
    const html = renderToStaticMarkup(<ArrivalsView {...stage({ view: "times" })}/>);
    expect(html.match(/class="ladder-row"/g)).toHaveLength(5);
    expect(html).toContain("internal descriptive evidence only");
    expect(html).not.toContain("null ·");
  });
  it("gives Compare a plain note with a way to Map and to Reported times", () => {
    { const view = "paired";
      const onState = vi.fn(), props = { ...stage({ view, t: 4 }), onState }, html = renderToStaticMarkup(<NoRecordsPage {...props}/>);
      expect(html).toContain(`${NOTE} Map and Reported times show this event&#x27;s reported times.`);
      expect(html).toContain("Adak, Alaska · 10 June 1996 · M7.9");
      expect(html).toContain("Pacific · 10 June 1996");
      const buttons = tree(NoRecordsPage(props)).filter(n => n.type === "button");
      buttons.find(b => b.props.children === "Map")!.props.onClick!();
      buttons.find(b => b.props.children === "Reported times")!.props.onClick!();
      expect(onState.mock.calls.map(([patch, live]) => [patch, live.t, live.a])).toEqual([[{ view: "story" }, 4, ""], [{ view: "times" }, 4, ""]]);
    }
  });
});

describe("Explore legend", () => {
  it("folds the key in free exploration and leaves it open on tour, its marks and counts inside either way", () => {
    const keyOf = (step: 1 | "explore", size = { w: 1440, h: 900 }) => {
      const html = renderToStaticMarkup(<StoryView {...input({ step, size })} arrivals={arrivals}/>), at = html.indexOf('class="story-legend story-key"');
      return html.slice(html.lastIndexOf("<details", at), html.indexOf("</details>", at));
    };
    for (const size of [{ w: 1440, h: 900 }, { w: 390, h: 844 }]) {
      expect(keyOf("explore", size)).toMatch(/^<details class="story-legend story-key"><summary>Reported times and published estimates<\/summary>/);
      expect(keyOf(1, size)).toMatch(/^<details class="story-legend story-key" open=""><summary>/);
    }
    for (const text of ["NTWC published estimate", "2 estimate–reported pairs in the NTWC table"]) expect(keyOf("explore")).toContain(text);
  });
});

describe("Checker round 1 — station picker, epicentre aim, provider credit", () => {
  // An event with more stations than Tōhoku.
  const ids = Array.from({ length: 13 }, (_, i) => `s${String(i + 1).padStart(2, "0")}`);
  const many: DemoManifest = { ...manifest, stations: ids.map(station_id => ({ ...stations[0], station_id, name: `Many ${station_id}` })),
    default_state: { ...manifest.default_state, selectedStationId: "s01", pinnedStationId: "s02" } };
  const manyProps = (extra: Parameters<typeof input>[0] = {}): StoryViewProps => ({ ...input(extra), manifest: many,
    geometry: { ...geometry, points: [geometry.points[0], ...ids.map((id, i) => ({ id, x: i * 2e6, y: 0 }))] },
    state: { ...input(extra).state, selectedStationId: "s01", pinnedStationId: "s02" },
    selected: { station: many.stations[0], status: "ready", records: records(many.stations[0]), error: null }, pinned: null });
  it("uses the same A selector for small and large station lists", () => {
    const html = renderToStaticMarkup(<StoryView {...manyProps({ size: { w: 1440, h: 900 } })}/>);
    expect(html).not.toContain("story-chip");
    const select = html.match(/<select aria-label="Station A">(.*?)<\/select>/)?.[1] ?? "";
    expect(select.match(/<option /g)).toHaveLength(13);
    expect(select).toContain('<option value="s01" selected="">Many s01 · s01</option>');
    const ocean = renderToStaticMarkup(<StoryView {...manyProps({ at: [1000, 9000] })}/>);
    expect(ocean).toContain('<option value="" selected="">No station under the lens</option>');
    expect(renderToStaticMarkup(<StoryView {...input({ step: "explore" })}/>).match(/<select aria-label="Station A">(.*?)<\/select>/)?.[1].match(/<option /g)).toHaveLength(10);   // Tōhoku as built
  });
  it("knows an event's epicentre from the index before its map loads, so the lens aims there from the first render", () => {
    const Probe = ({ entry }: { entry: EventEntry }) => { const { epicentre } = useStage(noRecordsView(entry), null, null, null, entry); return <p>{epicentre.join(",")}</p>; };
    const adak = { ...tohoku, event_id: "usp0007jcu", records: null, layers: null, x: -1376848, y: 6141947 };
    expect(renderToStaticMarkup(<Probe entry={adak}/>)).toBe("<p>-1376848,-6141947</p>");
  });
  it("credits the record providers the bundle names, and the reported-times sources when the event has a file", () => {
    const credits = (props: StoryViewProps) => { const html = renderToStaticMarkup(<StoryView {...props}/>); return html.slice(html.indexOf('class="story-credits"')); };
    expect(credits(input())).toContain("Records: Test publisher.");
    expect(credits(input())).not.toContain("Reported times:");
    const withFile = { ...input(), entry: { ...tohoku, arrivals: { path: "story-arrivals-v2/x.json", sha256: "0".repeat(64), bytes: 1 } } };
    expect(credits(withFile)).toContain("Reported times: NTWC and NCEI source records.");
  });
  it("shares the loaded terrain between the main map, comparison lenses, and paired maps", async () => {
    const decode = vi.fn<() => Promise<void>>().mockRejectedValueOnce(new Error("Image missing")).mockResolvedValue(undefined);
    vi.stubGlobal("Image", class { decode = decode; });
    const story = () => renderToStaticMarkup(<StoryView {...input({ compare: true })}/>);
    const paired = (pinned: string | null) => renderToStaticMarkup(<PairedView {...input({ view: "paired", pinned })}/>);
    try {
      await expect(loadLandDetail()).rejects.toThrow("Image missing");
      expect(story()).not.toContain('clip-path="url(#events-land-clip)"');
      await Promise.all([loadLandDetail(), loadLandDetail()]);
      const main = story(), pair = paired("saip"), overview = paired(null);
      for (const html of [main, pair, overview]) {
        expect(html).toContain('clip-path="url(#events-land-clip)"');
        expect(html).toContain("NOAA ETOPO2v2c relief (2006)");
        expect(html).not.toContain('class="story-coast"');
      }
      expect(main).toContain('id="story-lens-b"');
      expect(pair).toContain('class="pair-map__svg"');
      expect(overview).not.toContain('class="pair-map__svg"');
      expect(main.match(/href="#story-world"/g)).toHaveLength(3);
      expect(pair.match(/href="#story-world"/g)).toHaveLength(3);
      expect(decode).toHaveBeenCalledTimes(2);
    } finally { vi.unstubAllGlobals(); }
  });
});
