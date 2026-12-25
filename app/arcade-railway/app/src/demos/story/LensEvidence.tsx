import {useMemo} from "react";
import type {CSSProperties} from "react";
import {isSlice} from "../slices";
import type {AnySelection} from "../types";
import {SliceChart} from "../RecordChart";
import {hourlySamples} from "./ClockColumn";
import {LEFT,TOP,PIXEL_M,type GridPair} from "./gridPair";
import {samplePair} from "./gridSample";
import type {Pt} from "./layers";
import "./LensEvidence.css";

type Props={
  a:AnySelection|null; b:AnySelection|null; origin:string; level:number;
  location?:string; pair:GridPair|null; point:Pt; hover:boolean;
  styles:{record:CSSProperties; support:CSSProperties; read:CSSProperties};
  retry:(id:string)=>void; evidence:(id:string)=>void; swap?:()=>void;
};
const duration=(seconds:number)=>{
  const minutes=Math.round(seconds/60);
  return Math.floor(minutes/60)+" h "+String(minutes%60).padStart(2,"0")+" min";
};

function Gauge({selection,side,props}:{selection:AnySelection;side:"A"|"B";props:Props}){
  const {station,records}=selection;
  const time=Date.parse(props.origin)+props.level*600000;
  const counts=useMemo(()=>records?hourlySamples(records,"display",props.origin):null,[records,props.origin]);
  const max="product" in station&&station.product==="water_level"?10:60;
  return <>
    <h2><span className={"story-tag story-tag--"+side.toLowerCase()}>{side}</span> {station.name}</h2>
    {isSlice(selection)&&selection.records ? <>
      <SliceChart station={selection.station} records={selection.records} cursorMs={time} compact height={124} role={side==="A"?"selected":"pinned"}/>
      {counts && <><div className="lens-bins" role="img" aria-label={"Hourly samples from origin: "+counts.join(", ")}>
        {counts.map((v,i)=><span key={i} title={i+"–"+(i+1)+" h · "+v+" of "+max+" readings"}
          style={{height:Math.max(5,100*(v??0)/max)+"%",background:v?"":"#697991"}} data-now={i===Math.floor(props.level/6)}/>)}
      </div><p>Samples per hour · 0–30 h · up to {max}</p></>}
      <button type="button" onClick={()=>props.evidence(station.station_id)}>Rows &amp; sources</button>
    </>:selection.status==="error"?<button type="button" onClick={()=>props.retry(station.station_id)}>Retry NOAA record</button>:<p role="status">Loading NOAA water levels…</p>}
    {side==="B"&&props.swap&&<button type="button" onClick={props.swap}>Make primary</button>}
  </>;
}

export function LensEvidence(props:Props){
  const {a,b,styles,point,pair,level,hover}=props;
  const col=Math.floor((point[0]-LEFT)/PIXEL_M),row=Math.floor((point[1]-TOP)/PIXEL_M);
  const cell=pair&&samplePair(pair,point);
  const area=useMemo(()=>{
    if(!pair)return null;
    const tiles=[],bins=Array<number>(30).fill(0);
    let valid=0,reached=0;
    for(let y=row-4;y<=row+4;y++)for(let x=col-4;x<=col+4;x++){
      const i=y*pair.width+x;
      if(x<0||y<0||x>=pair.width||y>=pair.height||pair.mask[i]){
        tiles.push("missing");continue;
      }
      const first=Math.min(pair.a[i],pair.b[i]),last=Math.max(pair.a[i],pair.b[i]);
      valid++;
      bins[Math.min(29,Math.floor(last/3600))]++;
      if(last<=level*600)reached++;
      tiles.push(last<=level*600?"both":first<=level*600?"one":"later");
    }
    return {tiles,bins,valid,reached};
  },[pair,col,row,level]);
  const distribution=area&&<>
    <h2>Nearby travel estimates</h2>
    <div className="lens-bins" role="img" aria-label={"Cells by hour of later estimate: "+area.bins.join(", ")}>
      {area.bins.map((n,i)=><span key={i} title={i+"–"+(i+1)+" h · "+n+" cells"} data-now={i===Math.floor(level/6)}
        style={{height:Math.max(4,n*100/Math.max(...area.bins,1))+"%",opacity:n?1:0.22}}/>)}
    </div>
    <p>0–30 h · cells by hour of the later estimate</p>
  </>;
  const tileMap=area&&<div className="lens-local">
    <div className="lens-tiles" aria-hidden="true">{area.tiles.map((kind,i)=><i key={i} className={kind}/>)}</div>
    <div><h2>{hover?"Pointer":"Lens A"} · 9 × 9 cells</h2>
      <p>{area.valid?area.reached+" of "+area.valid+" valid cells reached on both grids":"No valid estimates here"}</p>
      <p>40 km cells · grey unavailable</p>
    </div>
  </div>;
  const from=Date.parse(props.origin)+level*600000;
  const records=a&&isSlice(a)?a.records:null;
  const samples=useMemo(()=>records?records.rows.filter(r=>{
    const time=Date.parse(r.timestamp_utc);
    return time>=from&&time<from+600000&&r.numeric_value!==null;
  }):null,[records,from]);
  const timing=<>
    {props.location&&<p><b>{props.location}</b> · Tap to inspect</p>}
    <h2>{hover?"Pointer":"Lens A"} · modeled travel</h2>
    {cell?.state==="valid"?<div className="lens-times">
      <span>ETOPO 2′ <b>{duration(cell.aSeconds)}</b></span>
      <span>GEBCO {pair?.pair==="point"?"2":"6"}′ <b>{duration(cell.bSeconds)}</b></span>
    </div>:<p>{cell?.reason==="Grid land"?"Land cell · no offshore estimate":cell?.reason??"Loading estimates…"}</p>}
  </>;
  return <>
    <section className="story-arm story-arm--side lens-data" style={styles.record} aria-label="Lens A evidence">
      {a?<Gauge selection={a} side="A" props={props}/>:<>{timing}{distribution}</>}
    </section>
    <section className="story-arm story-arm--side lens-data" style={styles.support} aria-label="Lens context">
      {b?<Gauge selection={b} side="B" props={props}/>:a?<>{samples&&level<180&&<div className="lens-window">
        <h2>Gauge A · {new Date(from).toISOString().slice(11,16)} UTC</h2>
        <p><b>{samples.length} readings</b> in this 10 min interval · NOAA CO-OPS</p>
        <p>Raw water levels include tides. Gaps stay blank.</p>
      </div>}{timing}{distribution}</>:<>
        {tileMap}<p>Hover to inspect. Tap a location or drag the map to move Lens A.</p></>}
    </section>
    <section className="story-arm story-arm--read lens-data" style={styles.read} aria-label="Lens reading">
      {a?tileMap:<><h2>Clock · +{duration(level*600)}</h2><p>Blue cells have reached both estimates. Gold cells have reached one.</p></>}
      {a&&b&&timing}
    </section>
  </>;
}
