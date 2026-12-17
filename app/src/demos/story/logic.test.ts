import { describe, expect, it } from "vitest";
import { clockLabel, seek, tick, toggle, utcAt, T_MAX } from "./clock";
import { contourStyle } from "./reveal";
import { capture, slot } from "./lensMath";
import type { Pt } from "./layers";
import { pinchView, placeLabel, toMap, toScreen, type KLimits } from "./StoryMap";
import { offScene, STEPS, stepBody, validateSteps, type Scene, type StoryStep } from "./steps";
import { parseStoryParams, storyQuery } from "./url";
import { parseState } from "../state";
import type { DemoManifest, EventEntry } from "../types";
// The Tōhoku station ids, as typed test-only input.
const STATION_IDS = ["1617760", "1770000", "21413", "21418", "32401", "46411", "9419750", "9461380", "saip", "valp"];

describe("story clock", () => {
  it("advances at the play rate and reports crossed published hours", () => {
    const r = tick({ t: 6.9, playing: true }, 0.25);
    expect(r.clock.t).toBeCloseTo(7.5);
    expect(r.crossed).toEqual([7]);
  });
  it("does not move while paused", () => {
    expect(tick({ t: 3, playing: false }, 5)).toEqual({ clock: { t: 3, playing: false }, crossed: [] });
  });
  it("stops at the end and restarts from zero on play", () => {
    const end = tick({ t: 29.9, playing: true }, 1).clock;
    expect(end).toEqual({ t: T_MAX, playing: false });
    expect(toggle(end)).toEqual({ t: 0, playing: true });
    expect(toggle({ t: 4, playing: true })).toEqual({ t: 4, playing: false });
  });
  it("seeking backwards crosses nothing; forwards crosses each hour once", () => {
    expect(seek({ t: 9, playing: false }, 2).crossed).toEqual([]);
    expect(seek({ t: 2.5, playing: false }, 5).crossed).toEqual([3, 4, 5]);
    expect(seek({ t: 2, playing: false }, 99).clock.t).toBe(T_MAX);
  });
  it("formats the clock and its UTC time from the USGS origin", () => {
    expect(clockLabel(7.5)).toBe("+7 h 30 min");
    expect(clockLabel(0)).toBe("+0 h 00 min");
    expect(clockLabel(2.999)).toBe("+3 h 00 min");
    expect(utcAt("2011-03-11T05:46:24.120Z", 7.5)).toBe("13:16 UTC");
  });
});

describe("hourly blue reveal", () => {
  it("never previews the next line or fills a missing hour", () => {
    expect(contourStyle(1, 0, false).opacity).toBe(0);
    expect(contourStyle(8, 7.999, false).opacity).toBe(0);
    expect(contourStyle(7, 8.5, false)).toEqual(contourStyle(7, 15, false));
    expect(contourStyle(10, 12, true).width).toBeGreaterThan(contourStyle(11, 12, false).width);
    expect(contourStyle(30, 31, false).late).toBe(true);
    expect(contourStyle(24, 25, false).late).toBe(false);
  });
  it("resets only the new line, independent of seek order and playback speed", () => {
    const style = (h: number, t: number) => contourStyle(h, t, false);
    expect(style(3, 3).colour).toEqual(style(2, 2).colour);
    expect(style(3, 3).colour).not.toEqual(style(2, 3).colour);
    expect(style(3, 3.5).colour).not.toEqual(style(3, 3).colour);
    expect(style(3, 3.5).colour).not.toEqual(style(3, 4).colour);
    expect(style(3, 3).width).toBeGreaterThan(style(3, 4).width);
  });
});

describe("lens", () => {
  it("captures the nearest station inside the radius only", () => {
    const r = 337_500;
    const stations = [{ id: "near", xy: [100000, 0] as [number, number] }, { id: "far", xy: [9e6, 0] as [number, number] }];
    expect(capture([0, 0], r, stations)).toBe("near");
    expect(capture([5e6, 0], r, stations)).toBeNull();
  });
  it("keeps the compare slot above the clock bar", () => {
    expect(slot(700, 360, 108, 44, 330, 848)).toEqual([700 + 108 + 44 + 165, 618]);
    expect(slot(700, 600, 108, 44, 330, 848)[1]).toBe(848 - 170);
  });
});

describe("map labels", () => {
  const lens = { cx: 200, cy: 200, r: 50 };
  it("are not drawn under a lens (the lens shows that spot magnified)", () => {
    expect(placeLabel(190, 195, "Tōhoku origin · 05:46 UTC", 800, [lens])).toBeNull();
    expect(placeLabel(400, 195, "Tōhoku origin · 05:46 UTC", 800, [lens])).toMatchObject({ anchor: "start", x: 410 });
  });
  it("are not drawn under the lens title either", () => {
    const title = { left: 380, top: 170, right: 620, bottom: 215 };
    expect(placeLabel(400, 200, "Tōhoku origin · 05:46 UTC", 800, [], "side", [title])).toBeNull();
    expect(placeLabel(400, 300, "Tōhoku origin · 05:46 UTC", 800, [], "side", [title])).not.toBeNull();
  });
  it("flip to the left near the right edge and stay on screen at the left", () => {
    expect(placeLabel(780, 100, "B · Saipan", 800, [])).toMatchObject({ anchor: "end", x: 770 });
    expect(placeLabel(-6, 100, "B · Saipan", 800, [])!.x).toBeGreaterThanOrEqual(4);
  });
  it("leave a point that is off screen unlabelled (its marker is gone too)", () => {
    expect(placeLabel(500, -600, "5 h", 1440, [])).toBeNull();
    expect(placeLabel(-2000, 300, "Tōhoku origin · 05:46 UTC", 1440, [])).toBeNull();
    expect(placeLabel(1500, 300, "B · Saipan", 1440, [])).toBeNull();
  });
  it("keep a centred label (a contour hour) inside the screen edges, like the side labels", () => {
    const half = ("20 h".length * 6.2 + 4) / 2;
    expect(placeLabel(2, 300, "20 h", 800, [], "middle")!.x - half).toBeCloseTo(4);
    expect(placeLabel(798, 300, "20 h", 800, [], "middle")!.x + half).toBeCloseTo(796);
    expect(placeLabel(400, 300, "20 h", 800, [], "middle")).toMatchObject({ anchor: "middle", x: 400 });
  });
  it("drop below the top edge when the point sits on it (the step 6 epicentre at 1440 × 900)", () => {
    expect(placeLabel(310, 5.7, "Tōhoku origin · 05:46 UTC", 1440, [])!.y).toBeGreaterThanOrEqual(14);
    expect(placeLabel(310, 200, "Tōhoku origin · 05:46 UTC", 1440, [])!.y).toBe(200);
  });
});

describe("pinch", () => {
  const v = { k: 1e-4, tx: 400, ty: 300 }, limits: KLimits = [2e-5, 6e-4];
  it("scales by the finger spread and keeps the map point under the fingers", () => {
    const from: [Pt, Pt] = [[100, 100], [200, 100]], to: [Pt, Pt] = [[50, 150], [250, 150]];
    const next = pinchView(v, from, to, limits), under = toMap(v, 150, 100), after = toScreen(next, under);
    expect(next.k).toBeCloseTo(2e-4);
    expect(after[0]).toBeCloseTo(150);
    expect(after[1]).toBeCloseTo(150);
  });
  it("clamps the zoom and survives touching fingers", () => {
    expect(pinchView(v, [[0, 0], [1, 0]], [[0, 0], [1e6, 0]], limits).k).toBe(6e-4);
    expect(Number.isFinite(pinchView(v, [[5, 5], [5, 5]], [[0, 0], [10, 0]], limits).k)).toBe(true);
  });
});

describe("guided steps", () => {
  it("authors ten steps whose Tōhoku steps name real stations", () => {
    expect(STEPS.map(s => s.id)).toEqual([0, 1, 2, 3, 4, 5, 6, 7, 8, 9]);
    expect(() => validateSteps(STATION_IDS)).not.toThrow();
    expect(() => validateSteps(["1617760"])).toThrow(/unknown station/);
  });
  it("never claims an arrival or warning time in step copy", () => {
    const entry = { event_id: "e", label: "Test", origin_time_utc: "2011-03-11T05:46:24.120Z", counts: { ntwc_pairs: 1, ntwc_pairs_with_position: 1 } } as EventEntry;
    for (const step of STEPS) expect(`${step.title} ${stepBody(step, { events: [entry], entry, arrivals: null })}`)
      .not.toMatch(/arrived|arrival time is|warning time is|minutes of warning/i);
    expect(STEPS[5]).toMatchObject({ id: 5, compare: true, lens: { station: "1617760" }, b: "saip" });
  });
  it("knows when the screen has moved away from a step's authored scene: lens subject (A), Compare, B or the clock (L15)", () => {
    /** The screen exactly as the step authors it. */
    const authored = (s: StoryStep): Scene => ({ subject: "station" in s.lens ? s.lens.station : null, nearTarget: true, b: s.b ?? "saip",
      compare: s.compare, t: s.t });
    for (const s of STEPS.filter(x => x.view === "story")) {
      expect(offScene(s, authored(s)), `step ${s.id}`).toBe(false);
      expect(offScene(s, { ...authored(s), t: s.t + 1 }), `step ${s.id} clock`).toBe(true);
      expect(offScene(s, { ...authored(s), compare: !s.compare }), `step ${s.id} compare`).toBe(true);
      expect(offScene(s, { ...authored(s), subject: authored(s).subject === "valp" ? "saip" : "valp" }), `step ${s.id} lens`).toBe(true);
    }
    const [one, two, three, five, six] = [STEPS[1], STEPS[2], STEPS[3], STEPS[5], STEPS[6]];
    expect(offScene(one, { ...authored(one), nearTarget: false })).toBe(true);    // open ocean, away from the epicentre
    expect(offScene(six, { ...authored(six), nearTarget: false })).toBe(true);
    expect(offScene(five, { ...authored(five), b: "valp" })).toBe(true);          // Compare steps author B too
    expect(offScene(three, { ...authored(three), b: "valp" })).toBe(false);       // B is not on screen without Compare
    // A step that plays is in its scene anywhere along its play (on entry it runs 0 → 8 h), and nowhere else.
    for (const t of [0, 4, 8]) expect(offScene(two, { ...authored(two), t })).toBe(false);
    expect(offScene(two, { ...authored(two), t: 9 })).toBe(true);
  });
});

describe("story URL: B is never A", () => {
  it("repairs a story link that pins the selected station", () => {
    const m = { default_state: { selectedStationId: "1617760", pinnedStationId: "saip", windowId: "common_day", productKey: "raw_value" },
      stations: STATION_IDS.map(station_id => ({ station_id })), windows: [{ id: "common_day" }] } as unknown as DemoManifest;
    const r = parseState("?view=story&selected=1617760&pinned=1617760", m);
    expect(r.state.pinnedStationId).toBe(STATION_IDS.find(id => id !== "1617760"));
    expect(r.issues.join(" ")).toMatch(/B cannot be the selected station/);
    expect(parseState("?view=story&selected=1617760&pinned=", m).state.pinnedStationId).toBeNull();
    expect(parseState("?view=paired&selected=saip&pinned=saip", m).state.pinnedStationId).toBe("1617760"); // every view
  });
});

describe("story URL", () => {
  it("round-trips story params and repairs bad values", () => {
    expect(parseStoryParams("?" + storyQuery({ t: 7.5, compare: true, step: 5, at: null, z: 1, from: null })).params).toEqual({ t: 7.5, compare: true, step: 5, at: null, z: 1, from: null });
    expect(parseStoryParams("?step=explore").params.step).toBe("explore");
    const bad = parseStoryParams("?t=99&step=12");
    expect(bad.params.t).toBe(T_MAX);
    expect(bad.params.step).toBe(1);
    expect(bad.issues).toEqual(["Invalid story step: step 2 restored.", "Story clock limited to 0–30 h."]);   // step 1 is the second of ten
  });
  it("lets the shared demo state accept the story view and its fields", () => {
    const manifest = { stations: STATION_IDS.map(station_id => ({ station_id })), windows: [{ id: "common_day" }],
      default_state: { selectedStationId: "1617760", pinnedStationId: "saip", windowId: "common_day", productKey: "raw_value" } } as unknown as DemoManifest;
    const parsed = parseState("?view=story&t=2&cmp=1&step=3", manifest);
    expect(parsed.state.view).toBe("story");
    expect(parsed.issues).toEqual([]);
  });
});
