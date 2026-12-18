import { useEffect, useMemo, useRef, useState } from "react";
import { formatUtc, formatValue, localYDomain, pointPath, selectWindow, yAxis } from "./chart";
import type { ProductKey, StationMetadata, StationRecords } from "./types";
import { plotDateContext } from "./layout";
import { SLICE_PRODUCT_LABEL, type SlicePoint, type SliceRecords, type SliceStation } from "./slices";

/** The chart's width, kept in step with its container. */
function useWidth() {
  const container=useRef<HTMLDivElement>(null);const [width,setWidth]=useState(360);
  useEffect(()=>{const element=container.current;if(!element)return;const observer=new ResizeObserver(entries=>{const w=entries[0]?.contentRect.width;if(w)setWidth(Math.max(240,Math.round(w)));});observer.observe(element);return()=>observer.disconnect();},[]);
  return [container,width] as const;
}

const month = new Intl.DateTimeFormat("en-US", { month: "short", timeZone: "UTC" });
/** Clock times alone read backwards across midnight. Keep the second line within the axis margin. */
function timeTicks(start: number, end: number, x: (t: number) => number, height: number) {
  const dated = Math.floor(start / 86400000) !== Math.floor(end / 86400000);
  const span = x(end) - x(start);
  const count = span < 150 ? 2 : span < 420 ? 3 : 5;
  return Array.from({ length: count }, (_, i) => {
    const t = start + i * (end - start) / (count - 1), d = new Date(t);
    return <text key={i} x={x(t)} y={height - (dated ? 21 : 16)} textAnchor={i === 0 ? "start" : i === count - 1 ? "end" : "middle"}>
      {d.toISOString().slice(11,16)}{dated && <tspan x={x(t)} dy={16}>{d.getUTCDate()} {month.format(d)}</tspan>}
    </text>;
  });
}

export type RecordChartProps={station:StationMetadata;records:StationRecords;windowId:string;productKey:ProductKey;role:"selected"|"pinned";cursorMs?:number;height?:number;compact?:boolean};
/** cursorMs marks the story clock: a time on the record, never an arrival. Points after it are dimmed, never removed. */
export function RecordChart({station,records,windowId,productKey,role,cursorMs,height=210,compact=false}:RecordChartProps) {
  const [container,width]=useWidth();
  const selected=useMemo(()=>selectWindow(records,windowId),[records,windowId]);
  const domain=useMemo(()=>localYDomain(selected.rows,productKey),[selected,productKey]);
  const product=station.products.find(p=>p.key===productKey)!;
  const axis=domain?yAxis(domain):null,left=axis?.left??64,right=20,top=14,bottom=40;
  const start=Date.parse(selected.support.start_utc),end=Date.parse(selected.support.end_utc_exclusive);
  const x=(t:number)=>left+(t-start)/Math.max(1,end-start)*(width-left-right);
  const y=(v:number)=>domain?height-bottom-(v-domain[0])/(domain[1]-domain[0])*(height-top-bottom):0;
  const cursor=cursorMs!==undefined&&cursorMs>=start&&cursorMs<end?cursorMs:null;
  const [path,after]=useMemo(()=>{if(cursor===null)return [pointPath(selected.rows,productKey,x,y),""];const at=(r:{observed_at_utc:string})=>Date.parse(r.observed_at_utc)<=cursor;
    return [pointPath(selected.rows.filter(at),productKey,x,y),pointPath(selected.rows.filter(r=>!at(r)),productKey,x,y)];},[selected,productKey,width,domain,height,cursor]);
  const valid=selected.rows.filter(r=>r[productKey]!==null);
  return <div className="record-chart" ref={container}>
    <h3>{product.label} <span>({product.units})</span></h3>
    <p className="chart-context">Datum: {station.vertical_reference} · UTC · station-local y-scale<span className="chart-date"> · {plotDateContext(selected.support.start_utc,selected.support.end_utc_exclusive)}</span></p>
    {domain&&product.available?<svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${station.name}: ${valid.length} actual ${product.label} measurements; independent station-local vertical scale. Points only; no interpolation.`}>
      {axis!.ticks.map(({v,label})=><g key={label}><line className="chart-grid" x1={left} x2={width-right} y1={y(v)} y2={y(v)}/><text x={left-8} y={y(v)+4} textAnchor="end">{label}</text></g>)}
      {timeTicks(start,end,x,height)}
      <path d={path} className={`record-points record-points--${role}`} fill="none" strokeWidth="2.6" strokeLinecap="round"/>
      {cursor!==null&&<><path d={after} className={`record-points record-points--${role} record-points--after`} fill="none" strokeWidth="2.6" strokeLinecap="round"/><line className="clock-cursor" x1={x(cursor)} x2={x(cursor)} y1={top} y2={height-bottom}/></>}
    </svg>:<div className="chart-empty" role="status">{!product.available?`${product.label} is not available in this station’s source.`:`No non-null ${product.label} values in this reviewed window.`} No other product substituted.</div>}
    {!compact&&<RecordValues records={records} windowId={windowId} productKey={productKey}/>}
  </div>;
}
/** The window's exact bounds and the first and last values at source precision, under a full chart (a compact card keeps them in its disclosure).
 * Hook-free: selectWindow cuts each window once per records object. */
export function RecordValues({records,windowId,productKey}:{records:StationRecords;windowId:string;productKey:ProductKey}) {
  const {support,rows}=selectWindow(records,windowId),valid=rows.filter(r=>r[productKey]!==null),first=valid[0],last=valid.at(-1);
  return <><p className="window-bounds">{windowId==="source_full"?"Station-specific full source · ":"Shared window · "}[{formatUtc(support.start_utc)}, {formatUtc(support.end_utc_exclusive)})</p>
    {first&&last&&<p className="value-context">First {formatValue(first[productKey]!)} at {formatUtc(first.observed_at_utc)}<br/>Last {formatValue(last[productKey]!)} at {formatUtc(last.observed_at_utc)} · {valid.length.toLocaleString("en-US")} values</p>}</>;
}
/** A schema-2 record's display window, exactly. */
export const SliceWindow=({w}:{w:SliceRecords["window"]})=><p className="window-bounds">{w.label} · [{formatUtc(w.start_utc)}, {formatUtc(w.end_utc_exclusive)})</p>;

export type SliceChartProps={station:SliceStation;records:SliceRecords;role:"selected"|"pinned";cursorMs?:number;height?:number;compact?:boolean;closeUp?:{start:number;end:number}};
/** A display-only cut of the source segments. Missing sample times also break a regular CO-OPS trace. */
export function traceWindow(source: SlicePoint[][], start: number, end: number, cadenceMs: number) {
  const traces: SlicePoint[][] = [];
  for (const segment of source) {
    let line: SlicePoint[] = [];
    for (const p of segment) {
      if (p.t < start || p.t > end) continue;
      if (line.length && p.t - line[line.length - 1].t > cadenceMs) line = [];
      if (!line.length) traces.push(line);
      line.push(p);
    }
  }
  return traces;
}
/** A records-schema-2 record on its display window: each segment one line, in file order. Lines never join across a segment boundary (a blank
 * row or a backward time step, slices.ts); nothing is sorted, filled or interpolated. cursorMs is the story clock: the line after it is dimmed. */
export function SliceChart({station,records,role,cursorMs,height=210,compact=false,closeUp}:SliceChartProps) {
  const [container,width]=useWidth();const {window:w}=records,label=SLICE_PRODUCT_LABEL[station.product];
  const start=closeUp?.start ?? Date.parse(w.start_utc),end=closeUp?.end ?? Date.parse(w.end_utc_exclusive);
  const segments=useMemo(()=>closeUp ? traceWindow(records.segments,start,end,station.product==="water_level"?360000:60000)
    : records.segments,[records,closeUp,start,end,station.product]);
  const domain=useMemo(()=>localYDomain(segments.flat().map(p=>({raw_value:p.v})),"raw_value"),[segments]);
  const axis=domain?yAxis(domain):null,left=axis?.left??64,right=20,top=14,bottom=40;
  const x=(t:number)=>left+(t-start)/Math.max(1,end-start)*(width-left-right);
  const y=(v:number)=>domain?height-bottom-(v-domain[0])/(domain[1]-domain[0])*(height-top-bottom):0;
  const cursor=cursorMs!==undefined&&cursorMs>=start&&(closeUp?cursorMs<=end:cursorMs<end)?cursorMs:null;
  const [path,after]=useMemo(()=>{
    const line=(s:SlicePoint[])=>s.map((p,i)=>`${i?"L":"M"}${+x(p.t).toFixed(2)},${+y(p.v).toFixed(2)}`).join("")+(s.length===1?"h0.01":"");
    if(cursor===null||closeUp)return [segments.map(line).join(""),""];
    // Inside a segment time never steps back (a backward step starts the next one), so the part up to the clock is a prefix; the dimmed
    // part starts at its last point, so the line stays whole.
    const parts=segments.map(s=>{const i=s.findIndex(p=>p.t>cursor);return i<0?[s,[]]:[s.slice(0,i),s.slice(Math.max(0,i-1))];});
    return [parts.map(([a])=>line(a)).join(""),parts.map(([,b])=>line(b)).join("")];},[segments,width,domain,height,cursor]);
  const n=segments.reduce((sum,s)=>sum+s.length,0);
  return <div className="record-chart" ref={container}>
    <h3>{label} <span>({station.units})</span></h3>
    <p className="chart-context">Datum: {station.vertical_datum} · UTC · station-local y-scale<span className="chart-date"> · {closeUp
      ? plotDateContext(new Date(start).toISOString(),new Date(end).toISOString()) : plotDateContext(w.start_utc,w.end_utc_exclusive)}</span></p>
    {closeUp && <p className="chart-context">6 h close-up · {n} samples{cursor===null && " · Clock outside this window"}</p>}
    {records.rows.length===0?<div className="chart-empty" role="status">This record has no rows in the display window.</div>
      :domain?<svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${station.name}: ${n} ${label} values in ${segments.length} line${segments.length===1?"":"s"}; a line breaks at every blank row and backward time step; independent station-local vertical scale. No interpolation.`}>
        {axis!.ticks.map(({v,label})=><g key={label}><line className="chart-grid" x1={left} x2={width-right} y1={y(v)} y2={y(v)}/><text x={left-8} y={y(v)+4} textAnchor="end">{label}</text></g>)}
        {timeTicks(start,end,x,height)}
        <path d={path} className={`record-points record-points--${role}`} fill="none" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"/>
        {cursor!==null&&<><path d={after} className={`record-points record-points--${role} record-points--after`} fill="none" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"/><line className="clock-cursor" x1={x(cursor)} x2={x(cursor)} y1={top} y2={height-bottom}/></>}
      </svg>:<div className="chart-empty" role="status">{closeUp ? "No measurements in this close-up." : "No row of this record has a value in the display window; blank rows are gaps."}</div>}
    {closeUp&&<p className="window-bounds">Full record coverage below:</p>}
    {!compact&&<SliceWindow w={w}/>}
  </div>;
}
