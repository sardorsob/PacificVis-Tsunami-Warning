import type { NavResult } from "./nav";

/** Keep a deliberate pause across picker openings, but start fresh on an explicit open. */
export function eventStartRequest(id: string, fromPicker: boolean, wasPaused: boolean, motionAllowed: boolean) {
  const paused = fromPicker && wasPaused;
  return { paused, activation: { id, play: !paused && motionAllowed } };
}

type Readiness = "idle" | "loading" | "ready" | "error";
type StartState = {
  exploring: boolean; motionOK: boolean; hidden: boolean; mapReady: boolean; mapFailed: boolean;
  model?: { status: Readiness; displayedLevel: number | null; max: number };
  published?: Readiness;
};

/** Starting is one-shot; a blocked or failed opening must not wait for a future retry. */
export function waveStartDecision(requested: boolean | undefined, s: StartState) {
  if (!requested) return "none";
  const status = s.model?.status ?? s.published;
  if (!s.exploring || !s.motionOK || s.hidden || s.mapFailed || !status || status === "error") return "discard";
  if (!s.mapReady || status !== "ready") return "wait";
  if (!s.model) return "published";
  if (s.model.displayedLevel !== 0) return "wait";
  return s.model.max > 0 ? "model" : "discard";
}
export const escapePausesMap = (result: NavResult) => result.nav.step === "explore" && result.effects.some(e => e.kind === "stopPlay");
