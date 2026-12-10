/** Lens geometry. Lens size and leader length never encode a quantity. */
import type { Pt } from "./layers";
export const LENS_RADIUS = 108, LENS_MAG = 3.2, B_LENS_RADIUS = 58, B_LENS_MAG = 3;

/** Nearest station within `radius` (map units), or null over empty ocean. */
export function capture(center: Pt, radius: number, stations: { id: string; xy: Pt }[]): string | null {
  let best: string | null = null, bestD = Infinity;
  for (const s of stations) { const d = Math.hypot(s.xy[0] - center[0], s.xy[1] - center[1]); if (d < radius && d < bestD) { bestD = d; best = s.id; } }
  return best;
}
/** Fixed screen slot for the pinned B lens: under the right arm, above the clock bar. */
export const slot = (cx: number, cy: number, r: number, gap: number, armWidth: number, viewH: number, ui = 1): Pt =>
  [cx + r + gap + armWidth / 2, Math.min(viewH - 170 * ui, cy + r + 150 * ui)];

export type MapCover = { left: number; right: number; top: number; bottom: number };
const LENS_CLEARANCE = 8, CAPTION_CLEARANCE = 24;
const clipTo = (x: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, x));
const hitsCover = ([x, y]: Pt, r: number, box: MapCover) =>
  Math.hypot(x - clipTo(x, box.left, box.right), y - clipTo(y, box.top, box.bottom)) <= r;

/** One placement for both emphasis sizes; it either marks the real station or is explicitly an inset. */
export function placeBLens(station: Pt, inset: Pt, a: Pt, aMax: number, bMax: number, w: number, h: number, covers: MapCover[]) {
  const [x, y] = station;
  const r = bMax + LENS_CLEARANCE;
  const offscreen = x < 0 || y < 0 || x > w || y > h;
  const nearA = Math.hypot(x - a[0], y - a[1]);
  // The anchored lens uses a short B label directly below its rim.
  const label = { left: x - 10, right: x + 10, top: y + bMax, bottom: y + bMax + CAPTION_CLEARANCE };
  const overlaps = (box: MapCover) => box.left < label.right && box.right > label.left && box.top < label.bottom && box.bottom > label.top;
  if (x >= r && x <= w - r && y >= r && label.bottom <= h && nearA >= aMax + r &&
      !hitsCover(a, aMax + 2, label) && !covers.some(box => hitsCover(station, r, box) || overlaps(box))) {
    return { center: station, mode: "anchored" } as const;
  }
  const hidden = nearA < aMax || covers.some(box => hitsCover(station, 8, box));
  return { center: inset, mode: offscreen ? "offscreen" : hidden ? "hidden" : "linked" } as const;
}
