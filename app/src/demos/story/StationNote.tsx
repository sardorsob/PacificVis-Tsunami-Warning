import { isSlice, isSliceStation, SLICE_PRODUCT_LABEL } from "../slices";
import type { AnySelection, AnyStation } from "../types";

export const typeLabel = (type: string) => type === "dart" ? "Deep-ocean DART buoy" : "Coastal tide gauge";
/** What a station's record is: its type (records schema 1), or its one product (schema 2 gives no station type). */
export const kindLabel = (s: AnyStation) => isSliceStation(s) ? SLICE_PRODUCT_LABEL[s.product] : typeLabel(s.station_type);

function windowSpan(s: AnySelection, windowId: string): [number, number] | null {
  if (isSlice(s)) return null; // a schema-2 record spans origin − 6 h to + 30 h: every clock time is inside it
  const w = s.records?.support.find(x => x.window_id === windowId);
  return w ? [Date.parse(w.start_utc), Date.parse(w.end_utc_exclusive)] : null;
}
const hhmm = (ms: number) => new Date(ms).toISOString().slice(11, 16);
/** When the clock is outside the loaded record: a time with no data, never a gap in the record. */
export function ClockNote({ s, windowId, cursorMs }: { s: AnySelection; windowId: string; cursorMs: number }) {
  const span = windowSpan(s, windowId);
  if (span && cursorMs >= span[1]) return <p className="story-arm__note">No record loaded for this time; the loaded record ends {hhmm(span[1])} UTC.</p>;
  if (span && cursorMs < span[0]) return <p className="story-arm__note">No record loaded for this time; the loaded record starts {hhmm(span[0])} UTC.</p>;
  return null;
}
