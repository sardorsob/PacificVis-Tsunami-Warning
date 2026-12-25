import {it,expect} from "vitest";
import {observations} from "./noaaObservations";
import type {SliceStation,SliceView} from "./slices";
const view={event:{event_id:"test"},window:{start_utc:"2011-03-11T00:00:00Z",end_utc_exclusive:"2011-03-11T01:00:00Z"}} as SliceView;
const station={station_id:"1617760",product:"one_minute_water_level",source:{source_id:"NOAA"}} as SliceStation;
const row=(minute:string,v:string)=>({t:"2011-03-11 00:"+minute,v,q:"p"});
const read=(data:ReturnType<typeof row>[],id="1617760")=>observations(view,station,{metadata:{id},data});
it("keeps zero and flags, breaks at blanks and missing samples",()=>{
  const record=read([row("00","0"),row("01",""),row("02","0.3"),row("04","-0.1")]);
  expect(record.segments.map(line=>line.map(p=>p.v))).toEqual([[0],[0.3],[-0.1]]);
  expect(record.rows[1]).toMatchObject({numeric_value:null,qc_json:{q:"p"}});
  expect(record.counts.blank).toBe(1);
});
it("rejects wrong gauges, malformed rows, reversals and empty windows",()=>{
  expect(()=>read([row("00","1")],"other")).toThrow();
  for(const rows of [[],[row("00","")],[row("00","nan")],[row("62","1")],[row("02","0"),row("01","1")]])
    expect(()=>read(rows)).toThrow();
});
