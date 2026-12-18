import { differenceWords, linkedReports, notDrawn, onClock, shownArrivals, type Report, type StoryArrivals } from "./arrivals";
import "./report-ruler.css";

const hour = 3_600_000;
const instant = (utc: string | null, minutes: number | null) => utc && onClock(minutes) ? Date.parse(utc) : null;
const marks = (r: Report) => [instant(r.estimate_utc, r.estimate_minutes), instant(r.reported_utc, r.reported_minutes)] as const;
type Bounds = { start: number; end: number };
const date = (utc: string) => utc.slice(0, 10);
const hhmm = (utc: string) => utc.slice(11, 16);

function Axis({ bounds, estimate, reported }: { bounds: Bounds; estimate: number | null; reported: number | null }) {
  const { start, end } = bounds;
  const left = new Date(start).toISOString(), right = new Date(end).toISOString();
  const acrossDates = date(left) !== date(right);
  const position = (time: number) => `${(time - start) / (end - start) * 100}%`;
  const hours = (end - start) / hour, step = hours === 1 ? hour / 12 : hour * Math.ceil(hours / 12);
  return <div className="report-ruler__axis">
    <svg width="100%" height={17} aria-hidden="true">
      <line className="report-ruler__rule" x1="0" x2="100%" y1={10} y2={10}/>
      {Array.from({ length: Math.ceil((end - start) / step) }, (_, i) => {
        const x = position(start + i * step);
        return <line key={i} className="report-ruler__tick" x1={x} x2={x} y1={6} y2={14}/>;
      })}
      <line className="report-ruler__tick" x1="100%" x2="100%" y1={6} y2={14}/>
      {estimate !== null && reported !== null && <line className="report-ruler__join"
        x1={position(estimate)} x2={position(reported)} y1={10} y2={10}/>}
      {estimate !== null && <svg x={position(estimate)} width="1" height="17" overflow="visible">
        <path className="report-ruler__estimate" d={estimate === reported ? "M-5 0H5L0 7Z" : "M-5 6H5L0 14Z"}/>
      </svg>}
      {reported !== null && <circle className="report-ruler__reported" cx={position(reported)} cy={10} r={4.5}/>}
    </svg>
    <div className="report-ruler__ends">
      <span><time dateTime={left}>{acrossDates && <>{date(left)}<br/></>}{hhmm(left)}</time></span>
      {!acrossDates && <span className="report-ruler__date">{date(left)}</span>}
      <span><time dateTime={right}>{acrossDates && <>{date(right)}<br/></>}{hhmm(right)}</time> UTC</span>
    </div>
  </div>;
}

function ReportRuler({ report, bounds }: { report: Report; bounds: Bounds | null }) {
  const r = report;
  const [estimate, reported] = marks(r);
  const axis = bounds && (estimate !== null || reported !== null) ? bounds : null;
  const startDate = axis ? date(new Date(axis.start).toISOString()) : null;
  const showDates = [r.estimate_utc, r.reported_utc].some(utc => utc && date(utc) !== startDate);
  const label = (utc: string) => <time dateTime={utc}>{showDates && `${date(utc)} `}{hhmm(utc)} UTC</time>;
  const delta = r.reported_minus_estimate_minutes;
  return <div className="report-ruler__row">
    <p className="report-ruler__summary">NTWC{delta !== null && ` · ${differenceWords(delta)}`}</p>
    <ul className="report-ruler__times">
      <li>{r.estimate_utc ? <><span aria-hidden="true">▽</span> Estimate {label(r.estimate_utc)}</> : "No estimate listed"}</li>
      <li>{r.reported_utc ? <><span aria-hidden="true">●</span> Reported {label(r.reported_utc)}</> : "No reported time listed"}</li>
    </ul>
    {axis && <Axis bounds={axis} estimate={estimate} reported={reported}/>}
    {notDrawn(r).map(note => <p className="report-ruler__note" key={note}>{note}</p>)}
    <details>
      <summary>NTWC row</summary>
      <p>{r.place_text} · Source cells: estimate {r.estimate_text ?? "not listed"} · reported {r.reported_text ?? "not listed"}</p>
      <p>{r.source_id} · Row {r.report_id}</p>
    </details>
  </div>;
}

/** Prepare the same UTC scale for both sides; callers can reuse it as the story clock moves. */
export function reportRulers(arrivals: StoryArrivals | "rejected" | null, a: string, b: string | null) {
  const file = shownArrivals(arrivals);
  if (!file || !a || !b || a === b) return { ruler: (_id: string) => null, closeUp: undefined };
  const exactRows = (stationId: string) => linkedReports(file, stationId)
    .filter(({ report, place }) => report.source === "ntwc" && place.record?.link === "same_provider_id")
    .map(({ report }) => report);
  const rows = new Map([[a, exactRows(a)], [b, exactRows(b)]]);
  const times = [...rows.values()].flat().flatMap(marks).filter(t => t !== null);
  const start = Math.floor(Math.min(...times) / hour) * hour;
  const bounds = times.length ? { start, end: Math.max(start + hour, Math.ceil(Math.max(...times) / hour) * hour) } : null;
  const rulers = new Map([...rows].map(([id, reports]) => [id, reports.length ? <section className="report-ruler"
    aria-label="NTWC timing ruler">{reports.map(report => <ReportRuler key={report.report_id} report={report} bounds={bounds}/>)}</section> : null]));
  // Give both records the same hour of lead-in. Never pick a time from a trace.
  const bothTimed = [...rows.values()].every(rs => rs.some(r => marks(r).some(t => t !== null)));
  const closeUp = bothTimed && bounds && bounds.end <= start + 4 * hour
    ? { start: start - hour, end: start + 5 * hour } : undefined;
  return { ruler: (id: string) => rulers.get(id) ?? null, closeUp };
}
