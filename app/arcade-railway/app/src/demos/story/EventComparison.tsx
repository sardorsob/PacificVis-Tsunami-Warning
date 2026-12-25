import {useEffect, useId, useRef, useState} from "react";
import {events, source} from "../publicData";
import {availableGridPair} from "./gridPair";
import {useSimulationField} from "./SimulationField";
import {useLandDetail} from "./StoryMap";
import "./EventComparison.css";

const choices=events.filter(e=>availableGridPair(e.id));
const elapsed=(level:number)=>Math.floor(level/6)+" h "+String(level%6*10).padStart(2,"0")+" min";
const clamp=(n:number,limit:number)=>Math.max(-limit,Math.min(limit,n));

function Panel({side,id,other,change,field,ready}:{
  side:string;id:string;other:string;change:(id:string)=>void;
  field:ReturnType<typeof useSimulationField>;ready:boolean;
}){
  const e=source(id);
  const detail=useLandDetail();
  const clip=useId();
  const [zoom,setZoom]=useState(1);
  const [x,y]=[(e.x-430.25)*40000,(e.y-212.75)*40000];
  const [[cx,cy],center]=useState([x,y]);
  const drag=useRef<{id:number;x:number;y:number}|null>(null);
  const map=useRef<HTMLDivElement>(null);
  const [ratio,setRatio]=useState(346/170);
  useEffect(()=>{
    const el=map.current!;
    const observer=new ResizeObserver(([{contentRect:r}])=>{if(r.width&&r.height)setRatio(r.width/r.height);});
    observer.observe(el);
    return ()=>observer.disconnect();
  },[]);
  // Fit the ocean height at 1× and keep the full projected width reachable by panning.
  const w=Math.min(34600000,17000000*ratio)/zoom,h=w/ratio;
  const movable=zoom>1||w<34600000;
  const left=clamp(cx,(34600000-w)/2)-w/2, top=clamp(cy,(17000000-h)/2)-h/2;
  function pan(dx:number,dy:number){
    center([clamp(left+w/2+dx*w,(34600000-w)/2),clamp(top+h/2+dy*h,(17000000-h)/2)]);
  }
  const scope=e.family==="component"?"One shock only":e.family==="point"?"Hypothetical point source":"Earthquake source";
  return <section aria-label={"Event "+side}>
    <label>{side}<select aria-label={"Event "+side} value={id} onChange={ev=>change(ev.target.value)}>
      {choices.map(c=><option key={c.id} value={c.id} disabled={c.id===other}>{c.utc.slice(0,10)} · {c.label} · {c.utc.slice(11,19)}</option>)}
    </select></label>
    <div className="duel-map" ref={map}>
      <svg role="img" aria-label={e.label+" · "+scope+". Drag or use arrow keys."} tabIndex={0}
        viewBox={[left,top,w,h].join(" ")} onKeyDown={ev=>{
          const dir:Record<string,number[]>={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]};
          const d=dir[ev.key];if(d){ev.preventDefault();pan(d[0]/8,d[1]/8);}
        }}
        onPointerDown={ev=>{if(movable){drag.current={id:ev.pointerId,x:ev.clientX,y:ev.clientY};ev.currentTarget.setPointerCapture(ev.pointerId);}}}
        onLostPointerCapture={()=>drag.current=null}
        onPointerMove={ev=>{if(drag.current?.id===ev.pointerId){
          const rect=ev.currentTarget.getBoundingClientRect();
          pan((drag.current.x-ev.clientX)/rect.width,(drag.current.y-ev.clientY)/rect.height);
          drag.current.x=ev.clientX;drag.current.y=ev.clientY;
        }}} style={{touchAction:movable?"none":"pan-y"}}>
        {ready && field.image}
        {detail && <>
          <path d={detail.land} fillRule="evenodd" fill="#ddd"/>
          <clipPath id={clip}><path d={detail.land} transform="scale(.0001)" clipRule="evenodd"/></clipPath>
          <image href={detail.relief} clipPath={"url(#"+clip+")"} transform="scale(10000)" x={-1730} y={-850}
            width={3460} height={1700} preserveAspectRatio="none"/>
        </>}
        <circle cx={x} cy={y} r={w/94} fill="#ffcb58" stroke="#00102a" strokeWidth={w/320}/>
      </svg>
      {field.status==="error" ? <button className="duel-retry" onClick={field.retry}>Retry map {side}</button> :
        !ready && <span role="status">Preparing maps…</span>}
    </div>
    <div className="duel-controls"><small>{scope}<br/>{e.family==="point"?"ETOPO 2′ / GEBCO 2′":"ETOPO 2′ / GEBCO 6′"}</small>
      <button aria-label={"Zoom out "+side} disabled={zoom===1} onClick={()=>setZoom(zoom/2)}>−</button>
      <button aria-label={"Reset map "+side} onClick={()=>{setZoom(1);center([x,y]);}}>{zoom}×</button>
      <button aria-label={"Zoom in "+side} disabled={zoom===8} onClick={()=>setZoom(zoom*2)}>+</button>
    </div>
  </section>;
}

export function EventComparison({initial,close}:{initial:string;close:()=>void}){
  const dialog=useRef<HTMLDialogElement>(null);
  const [a,setA]=useState(initial);
  const [b,setB]=useState(initial==="us6000qw60"?"official20110311054624120_30":"us6000qw60");
  const [level,setLevel]=useState(6);
  const [playing,play]=useState(false);
  const reduced=matchMedia("(prefers-reduced-motion: reduce)").matches;
  const first=useSimulationField(a,level),second=useSimulationField(b,level);
  const ready=first.displayedLevel===level && second.displayedLevel===level;
  // Keep the previous synchronized pair visible while the two rasters paint.
  const [frame,setFrame]=useState({a,b,first,second,level});
  useEffect(()=>{
    if(ready && (frame.level!==level||frame.a!==a||frame.b!==b||!frame.first.image))
      setFrame({a,b,first,second,level});
  },[ready,first,second,frame,a,b,level]);
  const held=!ready && !!frame.first.image && frame.a===a && frame.b===b &&
    first.status!=="error" && second.status!=="error";
  useEffect(()=>{dialog.current?.showModal();},[]);
  useEffect(()=>{
    if(!playing||!ready)return;
    if(level===180){play(false);return;}
    const timer=setTimeout(()=>setLevel(level+1),240);
    return ()=>clearTimeout(timer);
  },[playing,ready,level]);
  function toggle(){
    if(reduced){setLevel(level===180?0:level+1);return;}
    if(level===180)setLevel(0);
    play(!playing);
  }
  return <dialog ref={dialog} className="atlas-guide duel" aria-labelledby="duel-title" onClose={close}
    onKeyDown={ev=>ev.stopPropagation()}>
    <div className="duel-head"><header><h2 id="duel-title">Compare events</h2><button onClick={()=>dialog.current?.close()}>Close</button></header>
    <div className="duel-clock">
      <button disabled={!ready&&!playing} onClick={toggle}>{reduced?"Step":playing?"Pause":level===180?"Replay":"Play"}</button>
      <output>{elapsed(held?frame.level:level)}</output>
      <input type="range" aria-label="Time after each earthquake" min={0} max={180} value={level} aria-valuetext={elapsed(level)}
        onChange={ev=>{play(false);setLevel(ev.target.valueAsNumber);}}/>
    </div>
    </div><div className="duel-pair">
      <Panel key={"a"+a} side="A" id={a} other={b} change={id=>{play(false);setA(id);}} field={held?frame.first:first} ready={ready||held}/>
      <Panel key={"b"+b} side="B" id={b} other={a} change={id=>{play(false);setB(id);}} field={held?frame.second:second} ready={ready||held}/>
    </div>
    <p>Elapsed time from each origin (UTC) · <b>Blue</b> both estimates reached · <strong>Gold</strong> one estimate reached · Grey unavailable</p>
    <p>Modeled travel times only. Drag each map or use its arrow keys to pan.</p>
  </dialog>;
}
