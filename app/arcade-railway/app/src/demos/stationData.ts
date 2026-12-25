import {decodeStation} from "./loader";
import {decodeSliceStation,sliceView,noRecordsView,type SliceManifest} from "./slices";
import type {DemoManifest,StageGeometry,EventEntry,EventsIndex,ViewManifest} from "./types";
type Asset={file:string;bytes:number;sha256:string};
type Bundle={manifest:SliceManifest|DemoManifest;files:Record<string,Asset>;points:StageGeometry["points"]};
let bundles:Record<string,Bundle>={};
async function verified(a:Asset,signal?:AbortSignal){
  const res=await fetch("/"+a.file,{mode:"same-origin",redirect:"error",cache:"no-store",signal});
  if(res.status!==200)throw Error("Station data unavailable");
  const b=await res.arrayBuffer();
  if(b.byteLength!==a.bytes)throw Error("Station file length mismatch");
  const h=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",b)),n=>n.toString(16).padStart(2,"0")).join("");
  if(h!==a.sha256)throw Error("Station checksum mismatch");
  signal?.throwIfAborted();return b;
}
export async function stationsIndex(index:EventsIndex,signal?:AbortSignal){
  const meta=document.querySelector<HTMLMetaElement>('meta[name="station-review"]');
  if(!meta||location.hostname!=="127.0.0.1"||Object.keys(bundles).length)return index;
  const a={file:"stations.index",bytes:Number(meta.dataset.size),sha256:meta.content};
  const data:Record<string,Bundle>=JSON.parse(new TextDecoder().decode(await verified(a,signal)));
  for(const e of index.events){
    const m=data[e.event_id]?.manifest;
    if(m)e.records={bundle_id:m.bundle_id,manifest_bytes:a.bytes,manifest_sha256:a.sha256};
  }
  bundles=data;
  return index;
}
export const hasRecords=()=>Object.keys(bundles).length>0;
export const points=(id:string)=>bundles[id]?.points??[];
export function stationManifest(entry:EventEntry):ViewManifest{
 const m=bundles[entry.event_id]?.manifest;
 return !m?noRecordsView(entry):m.schema_version==="2"?sliceView(m):m;
}
export async function loadTrace(m:Exclude<ViewManifest,{schema_version:null}>,id:string,signal:AbortSignal){
 const a=bundles[m.event.event_id]?.files[id];
 if(!a)throw Error("Unlisted station");
 const b=await verified(a,signal);
 if(m.schema_version==="2")return decodeSliceStation(b,m.stations.find(s=>s.station_id===id)!,m);
 return decodeStation(JSON.parse(new TextDecoder().decode(b)),m.stations.find(s=>s.station_id===id)!,m);
}
