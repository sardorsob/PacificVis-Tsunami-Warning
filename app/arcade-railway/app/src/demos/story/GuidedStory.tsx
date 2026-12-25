import {useEffect,useRef,useState} from "react";

const japan="official20110311054624120_30";
const chile="us20003k7a";
const gauges="&selected=1617760&pinned=9419750&layer=stations";
const stops=[
  {event:japan,view:"explore",query:"&layer=model&t=0",title:"Start off Japan",
    text:"The earthquake began at 05:46 UTC on 11 March 2011. Find the gold star off Japan. Press Play and follow the blue edge toward Hawaiʻi. Each step adds ten minutes to a travel estimate."},
  {event:japan,view:"explore",query:"&layer=model&t=7.5",title:"Two estimates, one ocean",
    text:"The clock now reads 7 h 30 min. Open Compare grids and switch between ETOPO and GEBCO. Choose Difference to see where the seafloor grids change the estimated travel time."},
  {event:japan,view:"explore",query:gauges+"&t=7.5&cmp=1",title:"Listen to two gauges",
    text:"Lens A marks Hilo, Hawaiʻi. Lens B marks Crescent City, California. Follow the white line on each water-level graph. The record includes tides and gaps. A gap means the gauge has no reading to show."},
  {event:japan,view:"paired",query:gauges+"&t=7.5&cmp=1",title:"Follow the same minute",
    text:"Move the clock across both records. Look for changes in the spacing of the peaks. Each gauge uses its own local zero and scale, so compare the timing of the changes."},
  {event:japan,view:"times",query:"",title:"What did observers report?",
    text:"Search for Hilo and then Crescent City. Compare NOAA’s reported durations. The gauge record, the reported time and the modeled map answer different questions. None tells us when people received a warning."},
  {event:chile,view:"explore",query:gauges+"&t=14.5",title:"Return to Hilo from Chile",
    text:"The Illapel earthquake began on 16 September 2015. Look at Hilo again, now 14 h 30 min after this earthquake. Choose Compare events and set the other map to Tōhoku to follow both journeys from their own origins."},
];
function href(i:number){
  const s=stops[i];
  return "/demos.html?view="+s.view+"&event="+s.event+s.query+"#story-"+(i+1);
}
export const storyStart=href(0);

export function GuidedStory({event,pause}:{event:string;pause?:()=>void}){
  const i=stops.findIndex((s,i)=>location.hash==="#story-"+(i+1)&&s.event===event);
  const [ended,end]=useState(false);
  const dialog=useRef<HTMLDialogElement>(null);
  const button=useRef<HTMLButtonElement>(null);
  useEffect(()=>{if(i>=0&&!ended)dialog.current?.showModal();},[i,ended]);
  if(i<0||ended)return null;
  return <>
    <button type="button" ref={button} aria-haspopup="dialog" onClick={()=>{pause?.();dialog.current?.showModal();}}>Story {i+1}/{stops.length}</button>
    <dialog className="atlas-guide guided-story" ref={dialog} aria-labelledby="stop-title"
      onKeyDown={e=>e.stopPropagation()} onClose={()=>button.current?.focus({preventScroll:true})}>
      <header><span>STOP {i+1} / {stops.length}</span>
        <button type="button" onClick={()=>{
          history.replaceState(history.state,"",location.pathname+location.search);
          dialog.current?.close();end(true);
        }}>End tour</button>
      </header>
      <h2 id="stop-title">{stops[i].title}</h2>
      <p>{stops[i].text}</p>
      <p>Choose Story {i+1}/{stops.length} to return here.</p>
      <footer>
        {i>0&&<a href={href(i-1)}>Back</a>}
        <button type="button" onClick={()=>dialog.current?.close()}>Explore this stop</button>
        {i+1<stops.length?<a href={href(i+1)}>Next stop →</a>:<a href="/?view=events">All events →</a>}
      </footer>
    </dialog>
  </>;
}
