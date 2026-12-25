import {useEffect,useRef,useState} from "react";
import {source} from "../publicData";
import legacy from "../reportIds.json";
import type {AnyStation} from "../types";
import {kicker} from "./ClockColumn";
import {usePageClock} from "./PairedView";
import {RepairNote,type StoryViewProps} from "./StoryView";
import {EventSelect,ViewSwitch} from "./ViewSwitch";

export const many=(n:number,one:string)=>n+" "+one+(n===1?"":"s");
const ids: Record<string,number>=legacy;
const paths=new Map<number,string>();
type Report={
  id:number;tsunamiEventId:number;typeMeasurementId:number;publish:boolean;doubtful?:string;
  locationName?:string;country?:string;distFromSource?:number;
  arrDay?:number;arrHour?:number;arrMin?:number;travHours?:number;travMins?:number;
};
const valid=(n:unknown,max:number):n is number=>typeof n==="number"&&Number.isInteger(n)&&n>=0&&n<=max;
function minutes(r:Report){
  if(!valid(r.travHours,999)||!valid(r.travMins,59))return null;
  return (r.travHours*60+r.travMins)||null;
}
const pad=(n:number)=>String(n).padStart(2,"0");
function arrival(r:Report){
  return valid(r.arrDay,31)&&r.arrDay>0&&valid(r.arrHour,23)&&valid(r.arrMin,59)
    ? "Day "+r.arrDay+" · "+pad(r.arrHour)+":"+pad(r.arrMin)+" UTC":"Initial time incomplete";
}
const distance=(r:Report)=>typeof r.distFromSource==="number"&&r.distFromSource>=0?r.distFromSource:Infinity;

async function reports(id:number,signal:AbortSignal){
  const seen=new Set<number>(), rows:Report[]=[];
  let pages=1,total=0;
  for(let page=1;page<=pages;page++){
    const url="https://www.ngdc.noaa.gov/hazel/hazard-service/api/v1/tsunamis/runups?tsunamiEventId="+id+
      "&typeMeasurementId=2&typeMeasurementId=3&itemsPerPage=200&page="+page;
    const res=await fetch(url,{signal,credentials:"omit",redirect:"error",referrerPolicy:"no-referrer"});
    if(!res.ok)throw Error();
    const d=await res.json();
    if(d.page!==page||!valid(d.totalPages,50)||!valid(d.totalItems,10000)||!Array.isArray(d.items)||
      d.items.length>200||(page>1&&(pages!==d.totalPages||total!==d.totalItems)))throw Error();
    pages=d.totalPages;total=d.totalItems;
    for(const row of d.items){
      if(!Number.isSafeInteger(row.id)||seen.has(row.id)||row.tsunamiEventId!==id||![2,3].includes(row.typeMeasurementId))
        throw Error();
      seen.add(row.id);
      if(row.publish===true)rows.push(row);
    }
  }
  if(seen.size!==total)throw Error();
  return rows;
}

function GaugeRows({id}:{id:number}){
  const [attempt,retry]=useState(0);
  const [rows,setRows]=useState<Report[]|null>();
  const [sort,order]=useState("time"),[query,search]=useState("");
  useEffect(()=>{
    const controller=new AbortController();
    setRows(undefined);
    reports(id,AbortSignal.any([controller.signal,AbortSignal.timeout(30000)]))
      .then(data=>{if(!controller.signal.aborted)setRows(data);})
      .catch(()=>{if(!controller.signal.aborted)setRows(null);});
    return ()=>controller.abort();
  },[id,attempt]);
  const credit=<a href={"https://www.ngdc.noaa.gov/hazel/view/hazards/tsunami/event-more-info/"+id}
    target="_blank" rel="noopener noreferrer">NOAA NCEI/WDS · Event {id} and original references ↗</a>;
  if(rows===undefined)return <p role="status">Requesting gauge reports from NOAA…</p>;
  if(!rows)return <div role="alert">Could not verify the complete NOAA response. {credit} <button onClick={()=>retry(attempt+1)}>Retry reports</button></div>;
  const key=(row:Report)=>sort==="time"?minutes(row)??Infinity:distance(row);
  const shown=rows.filter(r=>[r.locationName,r.country,r.id].join(" ").toLowerCase().includes(query.trim().toLowerCase()))
    .sort((a,b)=>key(a)-key(b)||a.id-b.id);
  return <section className="ladder-section" aria-label="NOAA gauge reports">
    <p>{credit}</p>
    <p className="story-small">Initial wave times use the reported UTC day of month. Bars show NOAA’s reported travel duration from its own source origin on a 0–30 hour scale. Missing times stay empty. Maximum wave times are excluded.</p>
    <div className="ladder-sort">
      <label>Find a gauge <input type="search" value={query} onChange={e=>search(e.target.value)}/></label>
      <button aria-pressed={sort==="time"} onClick={()=>order("time")}>Travel time</button>
      <button aria-pressed={sort==="distance"} onClick={()=>order("distance")}>Distance</button>
    </div>
    <p role="status">{shown.length} of {rows.length} published gauge reports · {shown.filter(r=>minutes(r)!==null).length} with duration</p>
    <ol className="ladder-rows">{shown.map(r=>{
      const time=minutes(r);
      return <li className="ladder-row" key={r.id}>
        <p><b>{[r.locationName,r.country].filter(Boolean).join(", ")||"Unnamed location"}</b> · {r.typeMeasurementId===2?"Tide gauge":"Deep-ocean gauge"} · #{r.id}
          {distance(r)!==Infinity && " · "+Math.round(distance(r))+" km"}</p>
        <p>{arrival(r)} · {time===null?"Duration unavailable":Math.floor(time/60)+" h "+pad(time%60)+" min"}</p>
        {time!==null && time<=1800 && <div aria-hidden="true" style={{background:"#334760",marginBlock:5}}>
          <div style={{width:time/18+"%",height:5,background:"var(--cab-cyan)"}}/></div>}
        {r.doubtful!=="n" && <p className="ladder-row__note">NOAA doubt flag · {String(r.doubtful??"unknown")}</p>}
      </li>;
    })}</ol>
  </section>;
}

export function ArrivalsView(props:StoryViewProps){
  const {entry,manifest}=props;
  const id=source(entry.event_id).noaa??ids[entry.event_id];
  const {live}=usePageClock(props,useRef<SVGSVGElement>(null),paths,
    (manifest.stations as readonly AnyStation[]).map(s=>s.station_id));
  return <main className="story story--paired story--ladder noaa-times" aria-label="Reported times">
    <header className="paired-head">
      <div><p className="story-kicker">{kicker(entry.origin_time_utc)}</p>
        <h1 className="story-title">Reported times</h1>
        <p className="story-small">{entry.label} · Historical gauge reports. These times do not establish wave onset or warning time. NOAA and USGS origins can differ, especially for earthquake sequences.</p>
        {id===5564 && <p>Origin clocks disagree. Do not compare these durations to the map clock.</p>}
      </div>
      <div className="paired-head__tools">
        <ViewSwitch entry={entry} view="times" onView={view=>props.onState({view},live())}/>
        <EventSelect events={props.events} value={entry.event_id} onEvent={event=>location.assign("?view=times&event="+encodeURIComponent(event))} onAll={()=>props.onAllEvents(live())}/>
      </div>
    </header>
    <RepairNote {...props}/>
    <GaugeRows key={id} id={id}/>
  </main>;
}
