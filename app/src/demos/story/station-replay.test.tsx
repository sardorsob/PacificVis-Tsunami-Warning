import { existsSync, readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { validateIndex } from "../loader";
import type { EventEntry } from "../types";
import { Overlay } from "./StoryMap";
import { ClockColumn } from "./ClockColumn";
import { arrivalDisplay, loadArrivals, markKind, stationReplay, type Accounting, type ArrivalMark } from "./arrivals";

const mark = (label: string, kind: ArrivalMark["kind"], minutes: number): ArrivalMark =>
  ({ key: `${label}:${kind}`, label, kind, minutes, xy: [0, 0], slot: 0, of: 1 });
const marks = [mark("Early gauge", "ntwc", 15), mark("Gauge A", "ntwc", 60), mark("Gauge B", "ntwc", 60),
  mark("Forecast only", "estimate", 90), mark("Tide C", "tide", 70), mark("Deep D", "deep", 73),
  mark("Later gauge", "ntwc", 100), mark("Before origin", "ntwc", -1), mark("Off the clock", "tide", 1800)];
const names = (group: ArrivalMark[]) => group.map(m => m.label);

describe("Discrete station report replay", () => {
  it("frames the same latest marks at exact times as the summary and never frames estimates", () => {
    const map = (t: number, replay = true) => renderToStaticMarkup(<svg><Overlay t={t} reportReplay={replay}
      view={{ k: 1, tx: 100, ty: 100 }} width={300} stations={[]} epicentre={[0, 0]} anchors={new Map()}
      aId={null} bId={null} marks={[mark("Only estimate", "estimate", 0), mark("A", "ntwc", 123),
        mark("B", "ntwc", 123), mark("C", "tide", 150)]}/></svg>);
    expect(map(0)).not.toContain("story-latest");
    expect(map(123 / 60).match(/class="story-latest"/g)).toHaveLength(2);
    expect(map(123 / 60).match(/story-report--ntwc story-report--on/g)).toHaveLength(2);
    expect(map(3).match(/class="story-latest"/g)).toHaveLength(3);
    expect(map(3, false)).not.toContain("story-latest");
  });
  it("uses the latest and next positioned reports per clock, with every tie and no estimates", () => {
    const { ntwc, ncei } = stationReplay(marks, 1.5);
    expect(names(ntwc.latest)).toEqual(["Gauge A", "Gauge B"]);
    expect(names(ntwc.next)).toEqual(["Later gauge"]);
    expect(names(ncei.latest)).toEqual(["Deep D"]);
    expect(ncei.next).toEqual([]);
  });

  it("is deterministic on backward seek, at start/end, and at a non-integer hour threshold", () => {
    const end = stationReplay(marks, 30), start = stationReplay(marks, 0);
    expect(end.ntwc.next).toEqual([]);
    expect(start.ntwc.latest).toEqual([]);
    expect(names(start.ntwc.next)).toEqual(["Early gauge"]);
    expect(names(stationReplay(marks, 73 / 60).ncei.latest)).toEqual(["Deep D"]);
    expect(names(stationReplay(marks, 73 / 60 - 0.000001).ncei.next)).toEqual(["Deep D"]);
    expect(stationReplay(marks, 30)).toEqual(end);
  });

  it("derives both groups only from the marks that are shown", () => {
    const { ntwc, ncei } = stationReplay(marks.filter(m => m.kind === "tide" || m.kind === "deep"), 1.5);
    expect(ntwc).toEqual({ latest: [], next: [] });
    expect(names(ncei.latest)).toEqual(["Deep D"]);
  });

  const entry: EventEntry = { event_id: "station-replay-test", label: "Test event", origin_time_utc: "2000-01-01T00:00:00Z",
    latitude: 0, longitude: 0, magnitude: 8, magnitude_type: "mw", records: null, layers: null, arrivals: null, x: 0, y: 0 };
  const display = { marks, accounting: {} as Accounting, unplaced: 0, beforeOrigin: 0, afterClock: 0 };
  const column = (e = entry, reported: typeof display | "rejected" | null = display) => renderToStaticMarkup(
    <ClockColumn t={1} entry={e} stationName={null} counts={null} alert={null} head reported={reported}><button>Other control</button></ClockColumn>);

  it("shows source-specific elapsed times and ties in the no-contour column while keeping disclosures", () => {
    const html = column();
    for (const text of ["Station report replay", "NTWC · USGS origin", "NCEI · NCEI origin", "Gauge A", "Gauge B", "Tide C", "1 h 10 min",
      "Reported times and published estimates", "Other control"]) expect(html).toContain(text);
    expect(html).not.toContain("Forecast only");
  });

  it("does not start the replay in place of listed contours or missing/rejected data", () => {
    const listed = { ...entry, layers: { bundle_id: "test", manifest_bytes: 1, manifest_sha256: "a".repeat(64) } };
    for (const html of [column(listed), column(entry, null), column(entry, "rejected")]) expect(html).not.toContain("Station report replay");
  });
});

const served = new URL("../../../demo-public/data/", import.meta.url);
const index = new URL("events.json", served);
it.skipIf(!existsSync(index))("matches the hash-verified source times across the served no-contour cohort", async () => {
  const events = validateIndex(JSON.parse(readFileSync(index, "utf-8")) as unknown).events.filter(event => !event.layers);
  expect(events.length).toBeGreaterThan(0);
  const request: typeof fetch = async url => new Response(new Uint8Array(readFileSync(new URL(String(url).slice("/data/".length), served))));
  for (const entry of events) {
    const data = await loadArrivals(entry, undefined, request);
    if (!data) continue;
    const { marks } = arrivalDisplay(data);
    for (const source of ["ntwc", "ncei"] as const) {
      const reports = data.reports.filter(r => r.source === source && r.site_id !== null &&
        r.reported_minutes !== null && r.reported_minutes >= 0 && r.reported_minutes < 1800);
      const at = (minute: number) => reports.filter(r => r.reported_minutes === minute)
        .map(r => `${r.report_id}:${markKind(r)}`).sort();
      const times = [...new Set(reports.map(r => r.reported_minutes!))].sort((a, b) => a - b);
      expect(stationReplay(marks, 30)[source].next, entry.event_id).toEqual([]);
      for (const [i, minute] of times.entries()) {
        const replay = stationReplay(marks, minute / 60)[source];
        expect(replay.latest.map(m => m.key).sort(), entry.event_id).toEqual(at(minute));
        expect(replay.next.map(m => m.key).sort(), entry.event_id).toEqual(at(times[i + 1] ?? Infinity));
      }
    }
  }
});
