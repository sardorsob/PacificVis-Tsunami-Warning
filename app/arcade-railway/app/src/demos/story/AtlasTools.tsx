import { GuidedStory, storyStart } from "./GuidedStory";
import { EventComparison } from "./EventComparison";
import { useEffect, useRef, useState } from "react";
import type { EventEntry } from "../types";
import { source } from "../publicData";
import "./AtlasTools.css";
import { EventSearch } from "./EventSearch";
import { eventPath, mapPath } from "../catalog.js";

function tour(entry: EventEntry) {
  const { family } = source(entry.event_id);
  const pages = [
    ["Find an earthquake", "Choose a star or a name in All events. Previous and Next move the lens between earthquakes. Dates and times use UTC. Drag the map or focus it and use the arrow keys. Use + and − to zoom."],
  ];
  if (family === "depth") {
    pages.push(["Compare the seafloor", "Open the depth comparison to inspect ETOPO and GEBCO offshore depths. The colours show depth. This location has no regional wave animation or travel clock."]);
  } else {
    pages.push(["Read the clock", (family === "point" ? "This example starts at a hypothetical earthquake point. " :
      family === "component" ? "This clock starts at one shock in a sequence and excludes the others. " : "") +
      "Move the time slider or use its arrow keys. The colours show where a wave could have travelled by that time. With reduced motion, the play control advances one step at a time."],
      ["Compare travel times", "Open the grid comparison. Switch between the two estimates at the same time, then choose Difference to see the gap. Check the legend for the direction of the difference. A finer grid can change an estimate without making it more accurate. Escape closes the comparison."]);
  }
  if (family!=="depth") pages.push(["Read the lens", "Hover over the map or tap to centre Lens A. The small squares show a 9 × 9 neighbourhood of 40 km cells. The histogram groups the later of the two estimates by hour. On phones, expand the panel and scroll for lens details."]);
  if (entry.records) pages.push(["Inspect station records", "Choose Station records and select a gauge. When a second gauge is available, use Add lens B to keep one in view, then Make primary to swap them. Compare records aligns both graphs in UTC. Each gauge measures height from its own local reference level."]);
  if(import.meta.env.MODE==="static"){
    if(family!=="depth")pages.push(["Compare two earthquakes","Choose Compare events to align both maps by elapsed time. Pick a different earthquake in either menu. Zoom each map separately and drag to follow a coastline."]);
    pages.push(["Check a reported time","Choose Reported times to search NOAA gauge reports. The initial wave and the largest wave can reach a gauge at different times."]);
  }
  return pages;
}

export function CompareEvents({entry,pause,home=false}:{entry:EventEntry;pause?:()=>void;home?:boolean}){
  const trigger=useRef<HTMLButtonElement>(null);
  const [comparing,setComparing]=useState(false);
  if(source(entry.event_id).family==="depth")return null;
  return <>
    <button className={home?"events-open":"event-compare"} type="button" aria-haspopup="dialog" ref={trigger}
      onClick={()=>{pause?.();setComparing(true);}}>Compare events</button>
    {comparing && <EventComparison initial={entry.event_id} close={()=>{setComparing(false);trigger.current?.focus({preventScroll:true});}}/>}
  </>;
}

export function AtlasTools({ entry, overview, pause }: { entry: EventEntry; overview?: boolean; pause?: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const [step, setStep] = useState(0);
  const [sharing, setSharing] = useState<boolean | null>(null);
  useEffect(() => {
    if (sharing !== null) dialog.current?.showModal();
  }, [sharing]);
  const [message, setMessage] = useState("");
  const address = useRef<HTMLInputElement>(null);
  const link = new URL(mapPath(entry.event_id), location.origin);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link.href);
      setMessage("Event link copied.");
    } catch {
      address.current?.focus();
      address.current?.select();
      setMessage("Copy the selected link using your device’s Copy command.");
    }
  };
  const pages = tour(entry);
  const move = (next: number) => {
    setStep(next);
    requestAnimationFrame(() => {
      title.current?.focus({preventScroll:true});
      dialog.current?.scrollTo(0, 0);
    });
  };
  const open = (share: boolean) => {
    pause?.();
    setSharing(share);
    setMessage("");
    move(0);
  };
  return <>
    {overview && import.meta.env.MODE === "static" && <EventSearch/>}
    {!overview && import.meta.env.MODE==="static" && <GuidedStory event={entry.event_id} pause={pause}/>}
    <button type="button" aria-haspopup="dialog" onClick={()=>open(false)}>{overview ? "Take the tour" : "Help"}</button>
    <button type="button" aria-haspopup="dialog" onClick={()=>open(true)}>Share</button>
    {sharing !== null && <dialog onClose={()=>setSharing(null)} className="atlas-guide" ref={dialog} aria-labelledby="guide-title" onKeyDown={e=>e.stopPropagation()}>
      <header><span>{sharing ? "TSUNAMI PROPAGATION EXPLORER" : `FIELD GUIDE · ${step + 1} / ${pages.length}`}</span>
        <button type="button" onClick={()=>dialog.current?.close()}>Close</button></header>
      <p>{entry.label}</p>
      <h2 id="guide-title" ref={title} tabIndex={-1}>{sharing ? "Share this event" : pages[step][0]}</h2>
      {sharing ? <>
        <p>This link opens the event map at its default view. It leaves out the clock, comparison and station selections.</p>
        {["127.0.0.1","localhost","[::1]"].includes(location.hostname) && <p>Local preview links work only on this device while the preview is running.</p>}
        <input ref={address} aria-label="Event link" readOnly value={link.href} onFocus={e=>e.currentTarget.select()}/>
        <button type="button" onClick={copy}>Copy event link</button>
        <p role="status">{message}</p>
      </> : <>
      {step===0 && import.meta.env.MODE==="static" && <a className="story-start" href={storyStart}>Start guided story · Japan to Chile →</a>}
      <p>{pages[step][1]}</p>
      <footer>
        {step > 0 && <button type="button" onClick={()=>move(step-1)}>Back</button>}
        {step + 1 < pages.length
          ? <button type="button" onClick={()=>move(step+1)}>Next</button>
          : <button type="button" onClick={()=>dialog.current?.close()}>Finish</button>}
      </footer></>}
      <p>Historical exploration only. Never use these maps for warnings or evacuation decisions.</p>
      <nav aria-label="Project resources">
        <a href="/credits.html">Methods, sources and limitations</a>
        {import.meta.env.MODE === "static" && <>
          <a href={eventPath(source(entry.event_id))}>Event details and comparisons</a>
          <a href="https://sardorsob.github.io/Tsunami-Propagation/" target="_blank" rel="noopener noreferrer" aria-label="Field guide on GitHub Pages (opens in a new tab)">Field guide ↗</a>
          <a href="/events/">Event guides</a>
          <a href="/mcp/">Local MCP setup</a>
        </>}
        <a href="https://github.com/sardorsob/Tsunami-Propagation" target="_blank" rel="noopener noreferrer" aria-label="GitHub (opens in a new tab)">GitHub ↗</a>
      </nav>
    </dialog>}
  </>;
}
