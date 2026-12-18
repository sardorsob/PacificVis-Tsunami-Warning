import { useMemo, type CSSProperties } from "react";
import { isSlice } from "../slices";
import { StationCard } from "../StationCard";
import type { AnySelection, ProductKey } from "../types";
import type { StoryArrivals } from "./arrivals";
import { utcAt } from "./clock";
import { reportRulers } from "./ReportRuler";
import { ThreeClocks } from "./ThreeClocks";

export const CAVEAT = "Contours are NOAA/NCEI published travel-time estimates: hours after the earthquake, computed from a point at the epicentre (not the full rupture), for the first wave only, with no wave height. A contour is not a time reported at any station, and not when a warning was issued.";
type Reading = { a: number; b: number } | null;
type ArmsProps = {
  /** The event lists published contours. */
  listed: boolean; clockOff: boolean;
  /** nearestName and a are null only for an event without a records bundle (no stations: the lens is always over open water). */
  ocean: boolean; atOrigin: boolean; nearestName: string | null; reading: Reading; t: number; originUtc: string;
  a: AnySelection | null; b: AnySelection | null; windowId: string; productKey: ProductKey;
  onRetry: (stationId: string) => void; onOpenEvidence: (stationId: string) => void;
  /** The reported-times file to show (shownArrivals), or null: then the record arm has no three-clocks strip. */
  arrivals: StoryArrivals | null;
  /** The native equivalent of pressing a map aperture. */
  onSwap?: () => void;
  styles: { record: CSSProperties; support: CSSProperties; read: CSSProperties };
};
/** The same cards follow the map and tour. Open water gets a point reading, never a stale chart. */
export function Arms(props: ArmsProps) {
  const { listed, ocean, atOrigin, nearestName, reading, t, originUtc, a, b, windowId, productKey, onRetry, onOpenEvidence, arrivals, onSwap, styles } = props;
  const cursorMs = Date.parse(originUtc) + t * 3_600_000, here = ocean ? null : a;
  const hereId = here?.station.station_id ?? "", bId = b?.station.station_id ?? null;
  const { ruler } = useMemo(() => reportRulers(arrivals, hereId, bId), [arrivals, hereId, bId]);
  const timing = { cursorMs, windowId, productKey };
  const clocks = (s: AnySelection) => arrivals && <ThreeClocks arrivals={arrivals} t={t}
    stations={[{ id: s.station.station_id, name: s.station.name }]}/>;
  const missing = nearestName === null ? <p className="story-arm__big">No station time series are loaded for this event.</p>
    : <><p className="story-arm__big">No station record here</p><p>No instrument measured this water. Nearest record: <b>{nearestName}</b>.</p></>;
  const point = !listed ? <><h2 className="story-arm__h">The clock here</h2>
        <p>{atOrigin ? <>The clock starts here, at the epicentre, at <b>0 h</b> ({utcAt(originUtc, 0)}).</> : "The clock follows station reports, not a wavefront at this point."}</p></>
        : <><h2 className="story-arm__h">Published clock here</h2>
        {atOrigin ? <p>The published clock starts here, at the epicentre, at <b>0 h</b> ({utcAt(originUtc, 0)}).
          NOAA/NCEI's first contour is the 1 h line around it.</p>
          : props.clockOff ? <p>Contour layer unavailable. No local estimate shown.</p>
          : reading ? <p>Nearest published contours: <b>{reading.a} h{reading.a !== reading.b && <> and {reading.b} h</>}</b>.
            {" "}These lines show model estimates, not a time reported at this point.</p>
          : <p>No published contour runs near this point.</p>}</>;
  const station = (s: AnySelection, tag: "A" | "B", style: CSSProperties) =>
    <section className="story-arm story-arm--side story-arm--card" style={style} aria-label={`Station ${tag}: ${s.station.name}`}>
      <StationCard selection={s} onSwap={tag === "B" ? onSwap : undefined} role={tag === "A" ? "selected" : "pinned"} compact {...timing}
        onRetryStation={onRetry} onOpenEvidence={onOpenEvidence} clocks={<>{ruler(s.station.station_id)}{clocks(s)}</>}/>
    </section>;
  return <>
    {here ? station(here, "A", styles.record) :
      <section className="story-arm story-arm--side" style={styles.record} aria-label="Station A: Open Pacific">
        {missing}{b && point}
      </section>}
    {b ? station(b, "B", styles.support) :
      <section className="story-arm story-arm--side" style={styles.support} aria-label={listed ? "Published clock at this point" : "The clock at this point"}>
        {point}
      </section>}
    <section className="story-arm story-arm--read" style={styles.read} aria-label="How to read this">
      <h2 className="story-arm__h">Read this as</h2>
      <p>{!here ? listed ? CAVEAT : "Marks light up as the clock reaches each published estimate or reported time; a filled mark takes its reported hour's colour."
        : <>The white line is the clock ({utcAt(originUtc, t)}); no time is picked from the record.{listed && <>
        {" "}The published contours{!b && ` near ${here.station.name}`} are model estimates, not {b ? "times reported at either station" : "a time reported there"}.</>}
        {!b && !isSlice(here) && <> Source: {here.station.source.publisher}.</>}</>}</p>
      {b && <p className="story-arm__note">Shared UTC axis and clock; heights stay station-local and are not compared.</p>}
    </section>
  </>;
}
