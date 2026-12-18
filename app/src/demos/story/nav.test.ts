import { describe, expect, it } from "vitest";
import { entryFor, keptPrev, reduce, type NavContext, type StoryNav } from "./nav";
import { parseStoryParams, storyQuery } from "./url";
// The Tōhoku station ids, as typed test-only input.
const STATION_IDS = ["1617760", "1770000", "21413", "21418", "32401", "46411", "9419750", "9461380", "saip", "valp"];

const ctx: NavContext = { motionOK: true, stationIds: STATION_IDS };
const at = (step: StoryNav["step"], extra: Partial<StoryNav> = {}): StoryNav =>
  ({ step, from: null, t: 0, compare: false, at: null, z: 1, a: "1617760", b: "saip", ...extra });
const kinds = (r: ReturnType<typeof reduce>) => r.effects.map(e => e.kind);

describe("navigation contract — explicit actions push", () => {
  it("starts the tour at step 0 without animating the map it leaves", () => {
    const nav = at("explore", { t: 12, compare: true, at: [1, 2], z: 2 });
    const r = reduce(nav, { type: "startTour" }, ctx);
    expect(r).toMatchObject({ history: "push", entered: true, before: nav, nav: { step: 0, t: 0 } });
    expect(kinds(r)).toEqual(["stopPlay"]);
  });
  it("Next enters the following step with its authored state", () => {
    const r = reduce(at(3, { t: 4, at: [100, 200], z: 2 }), { type: "next" }, ctx);
    expect(r.history).toBe("push");
    expect(r.nav).toMatchObject({ step: 4, t: 7.5, compare: false, a: "1617760", at: null, z: 1 });
    expect(kinds(r)).toEqual(["stopPlay", "aim", "focus"]);
  });
  it("Next runs on 6 → 7 → 8 → 9, each at its authored clock and lens, and does nothing on step 9", () => {
    expect(reduce(at(6, { t: 12 }), { type: "next" }, ctx)).toMatchObject({ history: "push", entered: true, nav: { step: 7, t: 30, compare: false } });
    expect(reduce(at(7, { t: 3, a: "21418" }), { type: "next" }, ctx)).toMatchObject({ history: "push", nav: { step: 8, t: 14.5, compare: false, a: "1617760" } });
    expect(reduce(at(8), { type: "next" }, ctx)).toMatchObject({ history: "push", entered: true, nav: { step: 9 } });
    expect(reduce(at(9), { type: "next" }, ctx)).toMatchObject({ history: "none", effects: [] });
  });
  it("step 2 plays 0 → 8 h, or jumps to 8 h under reduced motion", () => {
    const played = reduce(at(1), { type: "next" }, ctx);
    expect(played.nav.t).toBe(0);
    expect(played.effects).toContainEqual({ kind: "play", from: 0, until: 8 });
    const jumped = reduce(at(1), { type: "next" }, { ...ctx, motionOK: false });
    expect(jumped.nav.t).toBe(8);
    expect(kinds(jumped)).not.toContain("play");
  });
  it("step 5 pins Saipan as B and turns Compare on", () => {
    expect(reduce(at(4, { b: "valp" }), { type: "next" }, ctx).nav).toMatchObject({ step: 5, compare: true, a: "1617760", b: "saip" });
  });
  it("Explore keeps the reader's screen; Resume returns to the step they left, not step 1", () => {
    const explored = reduce(at(4, { t: 9, at: [1, 2], z: 3 }), { type: "explore" }, ctx);
    expect(explored).toMatchObject({ history: "push", nav: { step: "explore", from: 4, t: 9, at: [1, 2], z: 3 } });
    const resumed = reduce(explored.nav, { type: "resumeStory" }, ctx);
    expect(resumed).toMatchObject({ history: "push", nav: { step: 4, t: 7.5, at: null } });
    expect(reduce(at("explore"), { type: "resumeStory" }, ctx).nav.step).toBe(1);
  });
  it("Compare on picks a valid B when none is pinned or B equals A", () => {
    expect(reduce(at("explore", { b: null }), { type: "compareOn" }, ctx).nav).toMatchObject({ compare: true, b: "1770000" });
    expect(reduce(at("explore", { b: "1617760" }), { type: "compareOn" }, ctx).nav.b).toBe("1770000");
    expect(reduce(at("explore"), { type: "compareOn" }, ctx)).toMatchObject({ history: "push", nav: { compare: true, b: "saip" } });
    expect(reduce(at("explore", { compare: true }), { type: "compareOff" }, ctx)).toMatchObject({ history: "push", nav: { compare: false, b: "saip" } });
  });
  it("pinning can open Explore comparison without changing the behavior of a Paired pin", () => {
    const nav = at("explore");
    expect(reduce(nav, { type: "pin", id: "21418", compare: true }, ctx)).toMatchObject({ history: "push", nav: { b: "21418", compare: true } });
    expect(reduce(nav, { type: "pin", id: "21418" }, ctx)).toMatchObject({ history: "push", nav: { b: "21418", compare: false } });
    expect(reduce(nav, { type: "pin", id: nav.a, compare: true }, ctx)).toMatchObject({ history: "none", nav });
  });
  it("swaps exactly A and B without entering the step or touching playback", () => {
    const nav = at(5, { compare: true, t: 8.12345 });
    const swap = { type: "swapLenses", center: [123_456, 456_789], target: [-800_123, 354_456], z: 2.34567 } as const;
    const r = reduce(nav, { ...swap, center: [...swap.center], target: [...swap.target] }, ctx);
    expect(r).toEqual({
      before: { ...nav, at: [123.456, 456.789], z: 2.34567 },
      nav: { ...nav, a: "saip", b: "1617760", at: [-800.123, 354.456], z: 2.34567 },
      history: "push",
      effects: [{ kind: "aim", instant: true, point: [-800_123, 354_456] }],
    });
    expect(reduce(r.nav, { type: "swapLenses", center: [-800_123, 354_456], target: [0, 0], z: 2.34567 }, ctx).nav)
      .toMatchObject({ a: "1617760", b: "saip", step: 5, t: 8.12345, at: [0, 0] });
  });
  it.each([false, true])("exchanges the pinned pair independently of Story compare=%s", compare => {
    const nav = at("explore", { a: "21418", b: "valp", t: 15.1, compare, z: 2, at: [15, 80] });
    const result = reduce(nav, { type: "swapPair", target: [112500, -4000] }, ctx);
    expect(result).toMatchObject({ before: nav, history: "push", effects: [],
      nav: { ...nav, a: "valp", b: "21418", at: [112.5, -4] } });
    expect(reduce({ ...nav, b: null }, { type: "swapPair", target: null }, ctx).history).toBe("none");
  });
  it.each([{ compare: false }, { b: null }, { b: "1617760" }, { b: "unknown" }, { a: "unknown" }])(
    "does not swap an unavailable or invalid pair (%j)", extra => {
      const nav = at("explore", { compare: true, ...extra });
      expect(reduce(nav, { type: "swapLenses", center: [100, 200], target: [300, 400], z: 1 }, ctx))
        .toEqual({ nav, history: "none", effects: [] });
    },
  );
  it("clearing B pushes, turns Compare off, and is inert when nothing is pinned", () => {
    expect(reduce(at("explore", { compare: true }), { type: "unpin" }, ctx)).toMatchObject({ history: "push", nav: { b: null, compare: false } });
    expect(reduce(at("explore", { b: null }), { type: "unpin" }, ctx).history).toBe("none");
  });
  it("a station picked without map geometry keeps the lens point empty", () => {
    expect(reduce(at("explore", { at: [1, 2] }), { type: "lensSettle", at: null, z: 1, station: "valp", explicit: true }, ctx))
      .toMatchObject({ history: "push", nav: { a: "valp", at: null } });
  });
  it("pinning A as B is refused; pinning another station pushes", () => {
    expect(reduce(at("explore"), { type: "pin", id: "1617760" }, ctx).history).toBe("none");
    expect(reduce(at("explore"), { type: "pin", id: "valp" }, ctx)).toMatchObject({ history: "push", nav: { b: "valp" } });
  });
});

describe("navigation contract — story Back never fights browser Back", () => {
  it("goes back in history when the previous entry is that step", () => {
    const r = reduce(at(4), { type: "back" }, { ...ctx, prevEntryStep: 3 });
    expect(r.history).toBe("back");
    expect(r.nav.step).toBe(4); // the browser restores step 3 via popstate
    expect(kinds(r)).toEqual(["stopPlay"]);
  });
  it("replaces when the reader did not arrive from that step (deep link)", () => {
    expect(reduce(at(4), { type: "back" }, { ...ctx, prevEntryStep: null })).toMatchObject({ history: "replace", nav: { step: 3, t: 1 } });
  });
  it("goes from step 1 to step 0, and is inert on step 0", () => {
    expect(reduce(at(1, { t: 0 }), { type: "back" }, { ...ctx, prevEntryStep: 0 }).history).toBe("back");
    expect(reduce(at(1, { t: 0 }), { type: "back" }, ctx)).toMatchObject({ history: "replace", entered: true, nav: { step: 0 } });
    expect(reduce(at(0), { type: "back" }, { ...ctx, prevEntryStep: 9 })).toMatchObject({ history: "none", effects: [] });
  });
  it("resumes a step carried into another view (Story showing step 7) or the step Explore was entered from", () => {
    expect(reduce(at(7), { type: "resumeStory" }, ctx)).toMatchObject({ history: "push", entered: true, nav: { step: 7, t: 30 } });
    expect(reduce(at("explore", { from: 0 }), { type: "resumeStory" }, ctx).nav.step).toBe(0);
  });
});

describe("navigation contract — passive changes replace", () => {
  it("Return to this step restores the authored state without a new entry", () => {
    const r = reduce(at(5, { t: 20, b: "valp", at: [5, 5], z: 4 }), { type: "returnToStep" }, ctx);
    expect(r).toMatchObject({ history: "replace", nav: { step: 5, t: 7.5, b: "saip", compare: true, at: null, z: 1 } });
  });
  it("lens settle records the lens point and zoom, and the station under it", () => {
    expect(reduce(at(4), { type: "lensSettle", at: [10, 20], z: 2.5, station: "valp" }, ctx))
      .toMatchObject({ history: "replace", nav: { step: 4, at: [10, 20], z: 2.5, a: "valp" } });
    expect(reduce(at(4), { type: "lensSettle", at: [10, 20], z: 1, station: null }, ctx).nav.a).toBe("1617760");
    expect(reduce(at(4), { type: "lensSettle", at: [10, 20], z: 1, station: "valp", explicit: true }, ctx).history).toBe("push");
  });
  it("moving the lens onto B never leaves A and B the same station", () => {
    const r = reduce(at(5, { compare: true, b: "saip" }), { type: "lensSettle", at: [1, 2], z: 1, station: "saip" }, ctx);
    expect(r.nav.a).toBe("saip");
    expect(r.nav.b).toBe(STATION_IDS.find(id => id !== "saip"));
    expect(reduce(at(2, { b: "21418" }), { type: "next" }, ctx).nav).toMatchObject({ step: 3, a: "21418", b: STATION_IDS.find(id => id !== "21418") });
  });
  it("slider release and play end write the clock once", () => {
    expect(reduce(at("explore"), { type: "seekEnd", t: 11.25 }, ctx)).toMatchObject({ history: "replace", nav: { t: 11.25 } });
    expect(reduce(at(2), { type: "playEnd", t: 8 }, ctx)).toMatchObject({ history: "replace", nav: { t: 8 } });
  });
});

describe("navigation contract — popstate restores without writing", () => {
  it("stops play, aims instantly at the restored lens and never writes history", () => {
    const restored = at(3, { t: 1, a: "21418" });
    const r = reduce(at(2, { t: 4 }), { type: "popstate", nav: restored }, ctx);
    expect(r.history).toBe("none");
    expect(r.nav).toEqual(restored);
    expect(r.effects).toEqual([{ kind: "stopPlay" }, { kind: "aim", instant: true }, { kind: "focus", target: "step" }]);
  });
});

describe("Escape closes the topmost transient only", () => {
  it("leaves Escape to the open evidence dialog, then pauses, then collapses the sheet, else nothing", () => {
    const e = { type: "escape" } as const;
    // The native modal <dialog> closes itself on Escape; the story must not also pause or collapse.
    expect(reduce(at(4), e, { ...ctx, evidenceOpen: true, playing: true, sheetExpanded: true })).toMatchObject({ history: "none", effects: [] });
    // Pausing is passive: the entry is replaced with the clock time it paused at (the caller passes the live clock).
    expect(reduce(at(4, { t: 20.1 }), e, { ...ctx, playing: true, sheetExpanded: true }))
      .toMatchObject({ history: "replace", nav: { t: 20.1 }, effects: [{ kind: "stopPlay" }] });
    expect(kinds(reduce(at(4), e, { ...ctx, sheetExpanded: true }))).toEqual(["collapseSheet"]);
    expect(reduce(at(4), e, ctx)).toMatchObject({ history: "none", effects: [] });
    expect(reduce(at(4), e, { ...ctx, evidenceOpen: true }).nav).toEqual(at(4));
  });
});

describe("history entries carry the step story Back needs", () => {
  it("a push records the step it came from; a replace keeps the entry's own previous step", () => {
    expect(entryFor({ step: 3, prev: 2 }, 4, "push")).toEqual({ step: 4, prev: 3 });
    expect(entryFor({ step: 3, prev: 2 }, 3, "replace")).toEqual({ step: 3, prev: 2 });
    expect(entryFor(null, "explore", "push")).toEqual({ step: "explore", prev: null });
  });
});

describe("reload keeps the story Back link", () => {
  it("keeps prev only when history.state belongs to this step", () => {
    expect(keptPrev({ step: 4, prev: 3 }, 4)).toBe(3);
    expect(keptPrev({ step: 4, prev: 3 }, 5)).toBeNull();
    expect(keptPrev(null, 4)).toBeNull();
    expect(keptPrev({ step: 4, prev: "bogus" }, 4)).toBeNull();
  });
});

describe("story URL — the URL is the screen", () => {
  it("round-trips lens point, zoom and the step to resume", () => {
    const params = { t: 9.5, compare: true, step: "explore" as const, at: [-4282, 3827] as [number, number], z: 2.25, from: 4 as const };
    expect(parseStoryParams(`?${storyQuery(params)}`)).toEqual({ params, issues: [] });
  });
  it("a step link without clock or compare opens that step as authored", () => {
    expect(parseStoryParams("?step=4").params).toMatchObject({ step: 4, t: 7.5, compare: false });
    expect(parseStoryParams("?step=5").params).toMatchObject({ step: 5, compare: true });
    expect(parseStoryParams("?step=2").params.t).toBe(0); // a link never auto-plays: it opens at the start, with Play this step
    expect(parseStoryParams("?step=4&t=0&cmp=1").params).toMatchObject({ t: 0, compare: true });
  });
  it("repairs bad lens, zoom and resume values", () => {
    const bad = parseStoryParams("?at=x,2&z=999&from=9");
    expect(bad.params).toMatchObject({ at: null, z: 20, from: null });
    expect(bad.issues.length).toBe(3);
  });
});
