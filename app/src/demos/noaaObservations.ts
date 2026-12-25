import type {SliceStation,SliceRecords,SliceView} from "./slices";
const iso=(t:number)=>new Date(t).toISOString();
export function observations(m:SliceView,s:SliceStation,json:unknown):SliceRecords{
  const response=json as {metadata?:{id:string};data?:Record<string,string>[]};
  if(response?.metadata?.id!==s.station_id||!Array.isArray(response.data)||response.data.length>4320)
    throw Error("NOAA did not return the requested station record.");
  const start=Date.parse(m.window.start_utc),end=Date.parse(m.window.end_utc_exclusive);
  const cadence=s.product==="water_level"?6:1;
  const rows:SliceRecords["rows"]=[],segments:SliceRecords["segments"]=[];
  let previous=-Infinity,blank=0;
  for(const {t,v,...qc} of response.data){
    const timestamp=t?.replace(" ","T")+":00Z",time=Date.parse(timestamp);
    if(!Number.isFinite(time)||iso(time).slice(0,16).replace("T"," ")!==t||time<=previous||
       typeof v!=="string"||(v!==""&&(!/^-?\d+(\.\d+)?$/.test(v)||!Number.isFinite(Number(v)))))
      throw Error("Unexpected NOAA timestamp or water level.");
    if(time<start||time>=end)continue;
    const value=v===""?null:Number(v);
    if(value===null)blank++;
    else{
      if(time-previous!==cadence*60000||rows.at(-1)?.numeric_value===null)segments.push([]);
      segments[segments.length-1].push({t:time,v:value});
    }
    previous=time;
    rows.push({event_id:m.event.event_id,source_id:s.source.source_id,station_key:"coops-"+s.station_id,
      sensor:"unknown",timestamp_utc:timestamp,numeric_value:value,value_state:value===null?"blank":"finite_numeric",
      timestamp_state:"reported_utc",duplicate_timestamp:false,units:"m",vertical_datum:"STND",
      qc_state:Object.keys(qc).length?"provided":"not_provided",qc_json:qc});
  }
  if(!segments.length)throw Error("NOAA returned no water levels in this window.");
  return {station_id:s.station_id,rows,segments,window:m.window,
    counts:{rows:rows.length,blank,duplicates_dropped:0,outside_window:0,backward_steps:0}};
}
