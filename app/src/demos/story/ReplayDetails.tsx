import release from "../../../../artifacts/releases/story-jma-replay-v1.json";
import type { ArrivalDisplay } from "./arrivals";
import { displayPlace } from "../placeNames";
import { clockLabel, hoursMinutes } from "./clock";
import { recoveredEvidence } from "./recoveredEvidenceData";

type Directory = (typeof release.events)[keyof typeof release.events];
const events: Record<string, Directory> = release.events;
const permitted = release.schema_version === 1 && release.release_id === "story-jma-replay-v1"
  && release.scope === "internal_directory_replay_only" && release.public_release_allowed === false
  && release.arrival_comparison_allowed === false && release.physical_arrival_records_released === 0;

function DirectoryReplay({ event, t }: { event: Directory; t: number }) {
  const reports = event.reports;
  const reached = reports.filter(r => r.seconds/3600 <= t);
  const last = reached.at(-1)?.seconds;
  const target = last ?? reports[0].seconds;
  const active = reports.filter(r => r.seconds === target);
  return <section aria-label="JMA station directory playback" className="directory-replay">
    <p>Japan · candidate match · JMA origin {event.originUtc.replace("T"," ").replace(/0+\+00:00$/, " UTC").replace("+00:00"," UTC").replace(". UTC"," UTC")}</p>
    <svg role="img" viewBox="0 -24 254 222" aria-label="JMA directory coordinates. Filled circles have reported; rings mark the latest group.">
      <rect width="254" y="-24" height="222" rx="6" fill="#fff"/>
      <text x="127" y="-7" textAnchor="middle" fontWeight="bold">JMA · {reached.length} of {reports.length} reports · {clockLabel(t)}</text>
      {[125,135,145].map(x => <g key={x} transform={`translate(${36 + (x-122)*8.4} 0)`}>
        <path d="M0 8V173" stroke="#d4dee4"/><text y="190" textAnchor="middle">{x}°E</text>
      </g>)}
      {[25,30,35,40].map(y => <g key={y} transform={`translate(0 ${10+(44-y)*8})`}>
        <path d="M36 0H244" stroke="#d4dee4"/><text x="2" y="4">{y}°N</text>
      </g>)}
      {[...reports].reverse().map(r => {
        const on = r.seconds/3600 <= t, latest = r.seconds === last;
        return <g key={r.line} transform={`translate(${36+(r.lonMin/60-122)*8.4} ${10+(44-r.latMin/60)*8})`}
          data-reached={on?"yes":"no"} data-latest={latest?"yes":"no"}>
          <title>{displayPlace(r.name)} · {r.code} · {r.owner}</title>
          <circle r="2.6" fill={on?"#00558a":"white"} stroke={on?"#00558a":"#757575"} strokeWidth="1.5"/>
          {latest && <circle r="6" fill="none" stroke="#00558a" strokeWidth="2"/>}
        </g>;
      })}
    </svg>
    <p>{last === undefined ? "First" : "Latest JMA report"} · {active.map(r=>displayPlace(r.name)).join(" · ")} · ≈ {Math.round(target/60)} min</p>
    <p>Filled: reported. Ring: latest. Approximate directory positions, not a wavefront. Nearby marks may overlap.</p>
    <details><summary>JMA bulletin · all reports</summary>
      <p>Derived from the <a href="https://www.data.jma.go.jp/eqev/data/bulletin/tsunami_e.html">JMA bulletin</a> and <a href="https://www.data.jma.go.jp/eqev/data/bulletin/data/tsunami/stat_e.txt">station list</a>. Historical site continuity and horizontal datum are unverified. These are not verified wave onsets.</p>
      <ul>{reports.map(r=><li key={r.line}>{displayPlace(r.name)} ({r.code}) · ≈ {Math.round(r.seconds/60)} min · {r.owner}</li>)}</ul>
    </details>
  </section>;
}

export function ReplayDetails({ display, t }: { display: Pick<ArrivalDisplay,"eventId"|"offMap">; t: number }) {
  const {eventId,offMap=[]}=display;
  const event = permitted && eventId && Object.hasOwn(events,eventId) ? events[eventId] : null;
  const reviewed = eventId ? recoveredEvidence(eventId)?.jma : null;
  const reached = offMap.filter(m=>m.minutes/60<=t);
  const last = reached.at(-1)?.minutes, next = offMap[reached.length]?.minutes;
  return <>
    {!!offMap.length && <div className="station-replay">
      <b>NTWC · {reached.length} of {offMap.length} times reached</b>
      <p>USGS origin · not plotted (coordinates unverified)</p>
      {[last,next].map((stamp,i)=>stamp===undefined?null:<p key={i}>{i?"Next":"Latest"} · ≈ {hoursMinutes(Math.round(stamp))} · {
        offMap.filter(r=>r.minutes===stamp).map(m=>m.label).join(" · ")}</p>)}
    </div>}
    {event && reviewed && reviewed.originUtc === event.originUtc && reviewed.minute === event.reports.length &&
      <DirectoryReplay event={event} t={t}/>}
  </>;
}
