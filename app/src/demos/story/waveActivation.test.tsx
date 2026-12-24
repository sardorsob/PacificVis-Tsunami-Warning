import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { reduce, type StoryNav } from "./nav";
import { useSimulationPlayback } from "./Simulation";
import { pauseAtGridEntry } from "./GridCompare";
import { escapePausesMap, eventStartRequest, waveStartDecision } from "./waveActivation";

const map = { exploring: true, motionOK: true, hidden: false, mapReady: true, mapFailed: false };
const model = { status: "ready" as const, displayedLevel: 0, max: 153 };

it("plays on the first picker opening; only an intentional pause or seek is carried through it", () => {
  expect(eventStartRequest("one", true, false, true).activation).toEqual({ id: "one", play: true });
  expect(eventStartRequest("two", true, true, true).activation).toEqual({ id: "two", play: false });
  const explicit = eventStartRequest("three", false, true, true);
  expect(explicit.activation).toEqual({ id: "three", play: true });
  expect(eventStartRequest("four", true, explicit.paused, true).activation.play).toBe(true);
  expect(eventStartRequest("hidden", false, false, false).activation.play).toBe(false);
});

it("honors Escape only when it pauses an active free Map clock, not a dialog, tour, or idle clock", () => {
  const nav: StoryNav = { step: "explore", from: null, t: 2, a: "A", b: null, at: null, z: 1, compare: false };
  const ctx = { motionOK: true, playing: true, stationIds: ["A"] };
  const escape = { type: "escape" as const };
  expect(escapePausesMap(reduce(nav, escape, ctx))).toBe(true);
  expect(escapePausesMap(reduce(nav, escape, { ...ctx, evidenceOpen: true }))).toBe(false);
  expect(escapePausesMap(reduce({ ...nav, step: 2 }, escape, ctx))).toBe(false);
  expect(escapePausesMap(reduce(nav, escape, { ...ctx, playing: false }))).toBe(false);
});

it("waits for the map and the right wave; a model must first display level zero", () => {
  expect(waveStartDecision(true, { ...map, model, mapReady: false })).toBe("wait");
  expect(waveStartDecision(true, { ...map, model: { ...model, status: "loading", displayedLevel: null } })).toBe("wait");
  expect(waveStartDecision(true, { ...map, model: { ...model, displayedLevel: 45 } })).toBe("wait");
  expect(waveStartDecision(true, { ...map, model })).toBe("model");
  expect(waveStartDecision(true, { ...map, published: "loading" })).toBe("wait");
  expect(waveStartDecision(true, { ...map, published: "ready" })).toBe("published");
  expect(waveStartDecision(true, map)).toBe("discard"); // station reports only
});

it("doesn't start on restored, cancelled, hidden, reduced-motion, tour, or failed openings", () => {
  expect(waveStartDecision(undefined, { ...map, model })).toBe("none");
  expect(waveStartDecision(false, { ...map, model })).toBe("none");
  for (const blocked of [{ hidden: true }, { motionOK: false }, { exploring: false }, { mapFailed: true }]) {
    expect(waveStartDecision(true, { ...map, model, ...blocked })).toBe("discard");
  }
  expect(waveStartDecision(true, { ...map, published: "error" })).toBe("discard");
  expect(waveStartDecision(true, { ...map, model: { ...model, status: "error" } })).toBe("discard");
  expect(waveStartDecision(true, { ...map, model: { ...model, max: 0 } })).toBe("discard");
});

it("opens at zero on activation, defaults to 45 and returns to a saved frame paused", () => {
  function Level({ activated, saved }: { activated: boolean; saved?: number }) {
    const modelPlayback = useSimulationPlayback(null, false, activated, { current: saved ?? null });
    return <output>{modelPlayback.level}{modelPlayback.playing && " playing"}</output>;
  }
  expect(renderToStaticMarkup(<Level activated/>)).toBe("<output>0</output>");
  expect(renderToStaticMarkup(<Level activated={false}/>)).toBe("<output>45</output>");
  expect(renderToStaticMarkup(<Level activated={false} saved={0}/>)).toBe("<output>0</output>");
  expect(renderToStaticMarkup(<Level activated={false} saved={27}/>)).toBe("<output>27</output>");
});

it("parks grid comparison at the last painted frame, not the next queued playback level", () => {
  const playback = { level: 45, playing: true, status: "ready" as const, displayedLevel: 44,
    seek(level: number) { this.level = level; this.playing = false; } };
  expect(pauseAtGridEntry({ ...playback, status: "loading" })).toBeNull();
  expect(playback.playing).toBe(true);
  const entry = pauseAtGridEntry(playback);
  expect(entry).toBe(44);
  expect(playback.level).toBe(44);
  expect(playback.playing).toBe(false);
});
