import {observations} from "./noaaObservations";
// Static edition only. The selector contains gauge locations, never measurements.
import gauges from "./gauges.json";
import {noRecordsView,sliceView,type SliceStation,type SliceView} from "./slices";
import type {EventEntry,EventsIndex,DemoManifest} from "./types";

type Gauge = {id:string; name:string; lat:number; lon:number; x:number; y:number; minutes:number};
const directory: Record<string,Gauge[]> = gauges;
const views = new Map<string,SliceView>();
const hour = 3600000;
const iso = (t:number) => new Date(t).toISOString();
const date = (t:number) => iso(t).slice(0,16).replaceAll("-","").replace("T"," ");
async function digest(data:Uint8Array<ArrayBuffer>){
  return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",data)),b=>b.toString(16).padStart(2,"0")).join("");
}
export const hasRecords=()=>true;
export const points=(id:string)=>(directory[id]??[]).map(({id,x,y})=>({id,x,y}));
export function stationManifest(entry:EventEntry){
  return views.get(entry.event_id)??noRecordsView(entry);
}
export async function stationsIndex(index:EventsIndex,signal?:AbortSignal){
  for(const e of index.events){
    const list=directory[e.event_id];
    if(!list || views.has(e.event_id))continue;
    const bytes=new TextEncoder().encode(JSON.stringify(list));
    const hash=await digest(bytes);
    signal?.throwIfAborted();
    const bundle_id="noaa-coops-"+e.event_id;
    const origin=Date.parse(e.origin_time_utc);
    const stations:SliceStation[]=list.map(g=>{
      const product=g.minutes===1?"one_minute_water_level":"water_level";
      const query=new URLSearchParams({product,application:"Tsunami_Propagation_Explorer",
        station:g.id,begin_date:date(Math.ceil((origin-6*hour)/60000)*60000),end_date:date(origin+30*hour-1),
        datum:"STND",time_zone:"gmt",units:"metric",format:"json"});
      return {station_id:g.id,display_station_key:"coops:"+g.id,name:g.name,product,
        latitude:g.lat,longitude:g.lon,units:"m",vertical_datum:"STND",
        source:{source_id:"NOAA CO-OPS "+g.id,url:"https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?"+query,sha256:""},
        coverage_fraction:0,longest_supported_minutes:0,coverage_rule_id:"nonblank samples / expected samples",rows:0};
    });
    const {event_id,origin_time_utc,latitude,longitude}=e;
    const view=sliceView({schema_version:"2",exporter_version:"1",bundle_id,evidence_state:"internal_descriptive_only",
      event:{event_id,origin_time_utc,latitude,longitude},stations,default_station_id:stations[0].station_id,
      window:{id:"display",label:"6 hours before to 30 hours after the origin",start_utc:iso(origin-6*hour),end_utc_exclusive:iso(origin+30*hour)},
      release:{release_id:"direct-coops",arrival_comparison_allowed:false,physical_arrival_records_released:0,
        continuous_nctr_field:"blocked_no_proxy",allowed_uses:["descriptive"],prohibited_uses:["warnings"]},
      config_sha256:hash,input_fingerprints:[],assets:[],geometry_path:"geometry.json",accounting:{station_count:list.length,rows:0}});
    view.default_state.pinnedStationId=stations[1].station_id;
    views.set(event_id,view);
    e.records={bundle_id,manifest_bytes:bytes.length,manifest_sha256:hash};
  }
  return index;
}

export async function loadTrace(m:SliceView|DemoManifest,id:string,signal:AbortSignal){
  if(m.schema_version!=="2")throw Error("Unsupported station format.");
  const s=m.stations.find(g=>g.station_id===id);
  if(!s?.source.url)throw Error("Unknown gauge.");
  const response=await fetch(s.source.url,{credentials:"omit",referrerPolicy:"no-referrer",redirect:"error",
    cache:"no-store",signal:AbortSignal.any([signal,AbortSignal.timeout(20000)])});
  if(!response.ok)throw Error("NOAA is unavailable. Try again later.");
  const bytes=new Uint8Array(await response.arrayBuffer());
  const records=observations(m,s,JSON.parse(new TextDecoder().decode(bytes)));
  const hash=await digest(bytes);
  signal.throwIfAborted();
  const cadence=s.product==="water_level"?6:1;
  s.source.sha256=hash;
  s.rows=records.rows.length;
  s.coverage_fraction=(s.rows-records.counts.blank)*cadence/2160;
  s.longest_supported_minutes=Math.max(...records.segments.map(segment=>segment.length-1))*cadence;
  return records;
}
