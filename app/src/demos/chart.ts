import type { Observation, ProductKey, StationRecords } from "./types";
import { utcMicros } from "./loader";

function pickWindow(records: StationRecords, windowId: string) {
  const support=records.support.find(s=>s.window_id===windowId);
  if(!support)throw new Error(`Reviewed window ${windowId} is unavailable for ${records.station_id}.`);
  const start=utcMicros(support.start_utc),end=utcMicros(support.end_utc_exclusive);
  return {support,rows:windowId==="source_full"?records.rows:records.rows.filter(r=>{const t=utcMicros(r.observed_at_utc);return t>=start&&t<end;}),coverageSpans:records.coverage_spans.filter(s=>s.window_id===windowId),gapBlocks:records.gap_blocks.filter(s=>s.window_id===windowId)};
}
// Verified records never change, so each window is cut once per records object: hook-free pieces (a card's disclosure) can read it on every clock tick.
const windows=new WeakMap<StationRecords,Map<string,ReturnType<typeof pickWindow>>>();
export function selectWindow(records: StationRecords, windowId: string) {
  let cut=windows.get(records);if(!cut)windows.set(records,cut=new Map());
  let w=cut.get(windowId);if(!w)cut.set(windowId,w=pickWindow(records,windowId));
  return w;
}
type Values=readonly Partial<Pick<Observation,ProductKey>>[];
export function localYDomain(rows: Values,productKey: ProductKey): [number,number] | null {
  let min=Infinity,max=-Infinity;
  for(const row of rows){const v=row[productKey];if(typeof v==="number"&&Number.isFinite(v)){min=Math.min(min,v);max=Math.max(max,v);}}
  if(!Number.isFinite(min))return null;
  const pad=max>min?(max-min)*0.05:Math.max(Math.abs(min)*0.00001,0.001);
  return [min-pad,max+pad];
}
export function pointPath(rows: readonly (Partial<Pick<Observation,ProductKey>> & Pick<Observation,"observed_at_utc">)[],productKey:ProductKey,x:(time:number)=>number,y:(value:number)=>number): string {
  let path="";for(const row of rows){const v=row[productKey];if(typeof v==="number"&&Number.isFinite(v))path+=`M${+x(Date.parse(row.observed_at_utc)).toFixed(2)},${+y(v).toFixed(2)}h0.01`;}
  return path;
}
export function formatValue(value:number): string {return new Intl.NumberFormat("en-US",{maximumFractionDigits:5}).format(value);}
/** The overview y axis: three ticks (bottom, middle, top of the local domain) at a precision that shows the tick step to three significant digits, and a
 * left gutter that fits the longest label. Exact source values stay in First/Last and Rows & sources (formatValue). */
export function yAxis(domain:[number,number]) {
  const step=(domain[1]-domain[0])/2, digits=Math.max(0,2-Math.floor(Math.log10(step)));
  const format=new Intl.NumberFormat("en-US",{minimumFractionDigits:digits,maximumFractionDigits:digits});
  // A tiny negative value rounds to zero: no "-0.000".
  const ticks=[0,0.5,1].map(f=>{const v=domain[0]+f*(domain[1]-domain[0]);return {v,label:format.format(v).replace(/^-(?=[0.,]+$)/,"")};});
  // ponytail: about 8 px a character fits 12 px ticks up to the 1.25 large-screen scale; measure the text if a font change outgrows it.
  return {ticks,left:8+8*Math.max(...ticks.map(t=>t.label.length))};
}
export function formatUtc(value:string): string {return value.replace("T"," ").replace(/(?:\.0+)?Z$/," UTC");}
