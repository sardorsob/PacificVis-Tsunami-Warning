import { T_MAX } from "./clock";
import type { Pt } from "./layers";
import { ownStep, STEPS, STORY_EVENT_ID, type StepId } from "./steps";

/** Story fields of the URL. With selected/pinned/window/product they restore the whole screen at any viewport size. */
export type StoryParams = {
  t: number; compare: boolean; step: StepId | "explore";
  /** Lens centre in display-CRS kilometres; null = the step's authored target (or the selected station). */
  at: Pt | null;
  /** Zoom relative to the fitted Pacific. */
  z: number;
  /** In Explore: the step to resume. */
  from: StepId | null;
};
export const STORY_FIELDS = ["t", "cmp", "step", "at", "z", "from"] as const;
/** Zoom limits relative to the fitted Pacific: the same range on every screen. */
export const Z_MIN = 0.25, Z_MAX = 20;
/** A step id in a URL value (0–9), or null. */
export const stepId = (v: string | null): StepId | null => v !== null && /^[0-9]$/.test(v) ? Number(v) as StepId : null;

/** Events open in free exploration unless a link names a step that belongs to its event (ownStep). A step of
 * another event that the link router could not repair (its event is not listed) opens free exploration, with a note. */
export function parseStoryParams(search: string, event = STORY_EVENT_ID): { params: StoryParams; issues: string[] } {
  const q = new URLSearchParams(search), issues: string[] = [], view = q.get("view"), radial = view === "radial";
  const params: StoryParams = { t: 0, compare: radial && !!q.get("pinned"), step: "explore", at: null, z: 1, from: null };
  // A retired station-lens link may carry the step from the view it left.
  const step = radial || view === "explore" ? null : q.get("step"), id = stepId(step);
  if (id !== null && ownStep(id, event)) params.step = id;
  else if (id !== null) issues.push(`Invalid event for story step ${id + 1}: free exploration opened.`);
  else if (step !== null && step !== "explore") issues.push("Invalid story step: free exploration opened.");
  // A hand-written step link opens that step as authored; the app always writes t and cmp itself.
  if (typeof params.step === "number") { const s = STEPS[params.step]; params.t = s.play ? s.play[0] : s.t; params.compare = s.compare; }
  const t = q.get("t");
  if (t !== null) {
    const n = Number(t);
    if (!Number.isFinite(n)) issues.push("Invalid story clock: the step's time restored.");
    else { params.t = Math.max(0, Math.min(T_MAX, n)); if (n !== params.t) issues.push(`Story clock limited to 0–${T_MAX} h.`); }
  }
  // Station lens showed a pinned B even when the old Story compare switch was off.
  const cmp = q.get("cmp");
  if (cmp !== null) { if (cmp === "1" || cmp === "0") params.compare = cmp === "1" || (radial && !!q.get("pinned")); else issues.push("Invalid compare flag: the step's setting restored."); }
  const at = q.get("at");
  if (at !== null) {
    const xy = at.split(",").map(Number);
    if (xy.length === 2 && xy.every(Number.isFinite)) params.at = [xy[0], xy[1]];
    else issues.push("Invalid lens position: the step's view restored.");
  }
  const z = q.get("z");
  if (z !== null) {
    const n = Number(z);
    if (!Number.isFinite(n)) issues.push("Invalid zoom: default restored.");
    else { params.z = Math.max(Z_MIN, Math.min(Z_MAX, n)); if (n !== params.z) issues.push(`Zoom limited to ${Z_MIN}–${Z_MAX}.`); }
  }
  const from = radial ? null : q.get("from");
  const fromId = stepId(from);
  if (fromId !== null && ownStep(fromId, event)) params.from = fromId;
  else if (from !== null && event === STORY_EVENT_ID) issues.push("Invalid resume step: ignored.");
  return { params, issues };
}
/** Defaults are left out so a plain story link stays short. */
export function storyQuery(p: StoryParams): string {
  const q = [`t=${Math.round(p.t * 100) / 100}`, `cmp=${p.compare ? 1 : 0}`, `step=${p.step}`];
  if (p.at) q.push(`at=${Math.round(p.at[0])},${Math.round(p.at[1])}`);
  if (p.z !== 1) q.push(`z=${Math.round(p.z * 100) / 100}`);
  if (p.from !== null) q.push(`from=${p.from}`);
  return q.join("&");
}
