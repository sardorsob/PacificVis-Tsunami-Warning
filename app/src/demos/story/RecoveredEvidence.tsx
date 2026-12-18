import { memo, useId, useState } from "react";
import { recoveredEvidence, type RecoveredEvent } from "./recoveredEvidenceData";
import "./recovered-evidence.css";

const binLabel = (hour: number, count: number) => `${hour} to <${hour + 1} h: ${count} report${count === 1 ? "" : "s"}`;
const originLabel = (utc: string) => utc.replace("T", " ").replace(/(?:Z|\+00:00)$/, " UTC")
  .replace(/\.\d+/, fraction => fraction.replace(/0+$/, "").replace(/\.$/, ""));

function HourCounts({ bins }: { bins: number[] }) {
  const control = useId(), max = Math.max(...bins);
  const first = bins.findIndex(n => n > 0), end = bins.length - [...bins].reverse().findIndex(n => n > 0);
  const [hour, setHour] = useState(first);
  const selected = binLabel(hour, bins[hour]);
  const counts = bins.flatMap((count, h) => count ? [binLabel(h, count)] : []);
  return <figure className="recovered-evidence__figure">
    <figcaption>Minute-precision reports per hour · All fall from {first} to &lt;{end} h</figcaption>
    <div aria-hidden="true" className="recovered-evidence__chart">
      <div className="recovered-evidence__scale"><span>{max}</span><span>0</span></div>
      <div className="recovered-evidence__bars">{bins.map((count, h) =>
        <span key={h} className={h === hour ? "recovered-evidence__selected" : undefined}>
          <span style={{ height: `${count / max * 100}%` }}/>
        </span>)}</div>
      <div className="recovered-evidence__ticks"><span>0</span><span>10</span><span>20</span><span>30</span></div>
    </div>
    <p className="recovered-evidence__axis">Hours since JMA origin</p>
    <div className="recovered-evidence__explore">
      <label htmlFor={control}>Explore an hour</label>
      <input id={control} type="range" min={0} max={bins.length - 1} step={1} value={hour}
        aria-valuetext={selected} onChange={event => setHour(event.currentTarget.valueAsNumber)}/>
      <p>{selected}</p>
    </div>
    <details>
      <summary>Hour counts as text</summary>
      <ul>{counts.map(text => <li key={text}>{text}</li>)}</ul>
      {counts.length < bins.length && <p>All other hours: 0 reports.</p>}
    </details>
  </figure>;
}

function JmaReports({ data }: { data: RecoveredEvent["jma"] }) {
  const { match, originUtc, minute, hour, day, blank, excluded, bins } = data;
  const hasReports = minute + hour + day + blank > 0, hasBins = bins.some(count => count > 0);
  return <div className="recovered-evidence__jma">
    <h3>Japan Meteorological Agency (JMA) · Tsunami bulletin</h3>
    {match === "outside_1997_2022" ? <p>Outside the screened JMA bulletin years (1997–2022).</p>
      : match === "no_match" ? <p>No event match was found in the screened JMA bulletin (1997–2022).</p>
      : <>
        <p>{hasReports ? "Candidate event match." : "Candidate match, but the bulletin lists no instrument reports."}
          {originUtc && <> JMA origin: <time dateTime={originUtc}>{originLabel(originUtc)}</time>.</>}
        </p>
        {hasReports && <>
          <p><strong>Reported time fields:</strong> {minute} minute-level · {hour} hour-only · {day} day-only · {blank} blank.</p>
          {hasBins ? <HourCounts bins={bins}/> : <p>No minute-level reports in the chart’s 0 to &lt;30 h window.</p>}
          <p className="recovered-evidence__note">{excluded} instrument {excluded === 1 ? "report excluded" : "reports excluded"} for incomplete times.
            Each hour includes its start, not its end. These are reports, not unique stations or verified wave onsets.
            Other catalogs may repeat them. Don’t add the counts.</p>
        </>}
      </>}
  </div>;
}

export const RecoveredEvidence = memo(function RecoveredEvidence({ eventId }: { eventId: string }) {
  const title = useId();
  const evidence = recoveredEvidence(eventId);
  if (!evidence) return null;
  const archives = [
    ["NOAA NDBC · Offshore", "station-file windows", evidence.offshore],
    ["NOAA CO-OPS · Coastal", "station windows", evidence.coastal],
    ["NOAA PMEL · Legacy", "files", evidence.legacy],
  ] as const;
  return <section className="recovered-evidence" aria-labelledby={title}>
    <h2 id={title} className="story-h">Selected-event evidence</h2>
    <div className="recovered-evidence__archive">
      <h3>Archive availability</h3>
      {archives.some(([, , [, n]]) => n > 0) ? <><dl>{archives.map(([label, unit, [numeric, searched]]) => <div key={label}>
        <dt>{label}</dt>
        <dd>{searched ? <><strong>{numeric} of {searched}</strong> {unit} returned numeric data</>
          : `No eligible ${unit}`}</dd>
      </div>)}</dl>
      <p className="recovered-evidence__note">Searches include unavailable files and failed requests but omit reference-only coastal checks. Numeric data show archive availability,
        not evidence of a tsunami signal or station continuity.</p></> :
        <p>No NOAA series qualified for this search beyond the reference check.</p>}
    </div>
    <JmaReports key={eventId} data={evidence.jma}/>
  </section>;
});
