import { useRef, useState } from "react";
import type { EventEntry } from "../types";
import { source } from "../publicData";
import "./AtlasTools.css";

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
  if (entry.records) pages.push(["Inspect station records", "Choose Station records and select a gauge. When a second gauge is available, use Add lens B to keep one in view, then Make primary to swap them. Compare aligns records in UTC. Each gauge measures height from its own local reference level."]);
  return pages;
}

export function AtlasTools({ entry, overview, pause }: { entry: EventEntry; overview?: boolean; pause?: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const [step, setStep] = useState(0);
  const pages = tour(entry);
  const move = (next: number) => {
    setStep(next);
    requestAnimationFrame(() => {
      title.current?.focus({preventScroll:true});
      dialog.current?.scrollTo(0, 0);
    });
  };
  return <>
    <button type="button" aria-haspopup="dialog" onClick={() => {
      pause?.();
      dialog.current?.showModal();
      move(0);
    }}>{overview ? "Take the tour" : "Help"}</button>
    <dialog className="atlas-guide" ref={dialog} aria-labelledby="guide-title" onKeyDown={e=>e.stopPropagation()}>
      <header><span>FIELD GUIDE · {step + 1} / {pages.length}</span>
        <button type="button" onClick={()=>dialog.current?.close()}>Close</button></header>
      <p>{entry.label}</p>
      <h2 id="guide-title" ref={title} tabIndex={-1}>{pages[step][0]}</h2>
      <p>{pages[step][1]}</p>
      <footer>
        {step > 0 && <button type="button" onClick={()=>move(step-1)}>Back</button>}
        {step + 1 < pages.length
          ? <button type="button" onClick={()=>move(step+1)}>Next</button>
          : <button type="button" onClick={()=>dialog.current?.close()}>Finish</button>}
      </footer>
      <p>Historical exploration only. Never use this atlas for warnings or evacuation decisions.</p>
      <a href="/credits.html">Methods, sources and limitations</a>
    </dialog>
  </>;
}
