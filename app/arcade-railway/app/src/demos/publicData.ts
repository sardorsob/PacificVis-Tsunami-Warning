import screened from "./screened.json";
import type { EventsIndex } from "./types";
import type { Coastline } from "./story/layers";

export const events = screened.events;
export const source = (id:string) => events.find(e=>e.id===id)!;
// The public picker omits magnitude. Distinguish shocks that share a name and UTC date.
function pickerLabel(e: typeof events[number]) {
  const sameDate = events.some(other => other.id !== e.id && other.label === e.label
    && other.utc.slice(0, 10) === e.utc.slice(0, 10));
  return sameDate ? `${e.label} · ${e.utc.slice(11, 16)} UTC` : e.label;
}
export const coast:Coastline={parts:[],closed:[false],landScale:"110m"};
export const index:EventsIndex={
  schema_version:"2", evidence_state:"internal_descriptive_only", default_event_id:"official20110311054624120_30",
  events:events.map(e=>({
    event_id:e.id,origin_time_utc:e.utc,label:pickerLabel(e),latitude:e.lat,longitude:e.lon,
    magnitude:Number.NaN,magnitude_type:"unavailable",records:null,layers:null,arrivals:null,
    x:Math.round((e.x-430.25)*40000),y:Math.round((212.75-e.y)*40000)
  }))
};
const pins:Record<string,string>=screened.pins;
export async function bytes(name:string,signal:AbortSignal):Promise<ArrayBuffer>{
  if(!Object.hasOwn(pins,name))throw Error("Unavailable comparison");
  const r=await fetch("/"+name,{mode:"same-origin",redirect:"error",signal});
  if(r.status!==200||r.headers.get("content-type")!=="application/octet-stream")throw Error("Missing comparison");
  const raw=await r.arrayBuffer();
  const data=import.meta.env.MODE==="static" ? await unpack(raw,name,signal) : raw;
  if(data.byteLength!==(name.endsWith(".depth.bin")?600*420*5:860*425*9))throw Error("Invalid comparison");
  const hash=await crypto.subtle.digest("SHA-256",data);
  if(Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,"0")).join("")!==pins[name])throw Error("Changed comparison");
  signal.throwIfAborted();return data;
}

// Static hosts may serve a gzip file unchanged or decode it via Content-Encoding.
async function unpack(raw:ArrayBuffer,name:string,signal:AbortSignal):Promise<ArrayBuffer>{
  if(new DataView(raw).getUint16(0)!==0x1f8b)return raw;
  const result=new Uint8Array(name.endsWith(".depth.bin")?600*420*5:860*425*9);
  const stream=new Blob([raw]).stream().pipeThrough(new DecompressionStream("gzip"));
  let offset=0;
  await stream.pipeTo(new WritableStream<Uint8Array>({
    write(chunk){
      result.set(chunk,offset);
      offset+=chunk.length;
    },
  }),{signal});
  if(offset!==result.length)throw Error("Incomplete comparison");
  return result.buffer;
}
