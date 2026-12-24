import { useEffect,useRef,useState } from "react";
import { EvidencePanel,SliceEvidencePanel } from "./evidence/EvidencePanel";
import { loadIndex,LatestRequest } from "./loader";
import { isSlice,loadBasemap,loadGeometry,loadStation,loadViewManifest,type SliceRecords } from "./slices";
import { eventsSearch,isEventsView,openSearch,parseEvent,parseEventsState,parseState,routeSearch,serializeState,stepSearch,type EventsState } from "./state";
import { loadArrivals,type StoryArrivals } from "./story/arrivals";
import { ArrivalsView } from "./story/ArrivalsView";
import { loadLayers,type Coastline,type StoryLayers } from "./story/layers";
import { entryFor,historyPrev,keptPrev,reduce,stepFocus,type NavResult,type StoryNav } from "./story/nav";
import { NoRecordsPage,PairedView } from "./story/PairedView";
import { EventsView,type EventsViewProps } from "./story/EventsView";
import { STEPS } from "./story/steps";
import { focusSoon,StoryView,type StoryViewProps } from "./story/StoryView";
import { availableSimulation,simulationFromEntry,simulationHistory } from "./story/Simulation";
import { parseStoryParams,stepId,type StoryParams } from "./story/url";
import { reducedMotion } from "./story/useStoryClock";
import { eventStartRequest } from "./story/waveActivation";
import type { AnySelection,AnyStation,DemoState,EventEntry,EventsIndex,StageGeometry,StationRecords,ViewManifest } from "./types";

const message=(error:unknown)=>error instanceof Error?error.message:"Unexpected data failure.";
/** A local simulation starts with its own progression, not with another event's station clock. */
const localOpen=(search:string,eventId:string)=>{
  if(!availableSimulation(eventId))return search;
  const q=new URLSearchParams(search);if(q.get("view")!=="explore")return search;
  q.delete("t");return `?${q}`;
};
type Loaded={index:EventsIndex;entry:EventEntry;issues:string[];search:string}&({manifest:ViewManifest}|{manifest:null;basemap:Coastline});
type EventChange=(id?:string,fromPicker?:boolean)=>void;
/** Recover focus only when navigation removed the previous control. Tour steps own their heading. */
function focusDestination() {
  if(document.activeElement!==document.body)return;
  const row=document.querySelector<HTMLElement>('.story--wide .events-row[aria-current="true"]');
  const target=row??document.querySelector<HTMLElement>(".story-title, .story--loading [role=alert] button");
  if(!target)return;
  if(target.matches("h1"))target.tabIndex=-1;
  target.focus({preventScroll:true});
}
/** The first screen's files: the events index, then the URL's event and the records manifest the index pins (verified before parsing, then read by
 * its schema; none for an event without records). All events (?view=events) loads only the index's shared basemap instead. The link is routed first
 * (routeSearch: a plain link opens All events, a misplaced step is repaired); `search` is the link the screen reads. */
export async function loadFirst(raw:string,signal?:AbortSignal,request:typeof fetch=fetch):Promise<Loaded> {
  const index=await loadIndex(signal,request),{search,issues:routed}=routeSearch(raw,index),{entry,issues}=parseEvent(search,index);
  const first={index,entry,issues:[...routed,...issues],search};
  return isEventsView(search)?{...first,manifest:null,basemap:await loadBasemap(index,signal,request)}:{...first,manifest:await loadViewManifest(entry,signal,request)};
}
/** The index's 1:110m basemap when the map needs it, else null: a listed layers bundle brings its own 1:50m coastline, so only an event that lists
 * none, or whose layers bundle failed to load (demo-bundle.md, "Map layers for other events"; it keeps the event within its 3 MB opening budget). */
export const basemapFor=(index:EventsIndex,entry:EventEntry,layersFailed:boolean,signal?:AbortSignal,request:typeof fetch=fetch)=>
  index.basemap&&(!entry.layers||layersFailed)?loadBasemap(index,signal,request):Promise.resolve(null);
/** The map when an event opens: its geometry (or, without records, the index's epicentre) and the basemap if it needs one; either failing offers Retry map. */
export const loadMap=(index:EventsIndex,entry:EventEntry,manifest:ViewManifest,signal?:AbortSignal,request:typeof fetch=fetch)=>
  Promise.all([loadGeometry(manifest,entry,signal,request),basemapFor(index,entry,false,signal,request)]);
export function DemoApp() {
  const [loaded,setLoaded]=useState<Loaded|null>(null);const [manifestError,setManifestError]=useState<string|null>(null);
  const [manifestAttempt,setManifestAttempt]=useState(0);const [eventChange,setEventChange]=useState(0);
  const [request]=useState(()=>new LatestRequest<Loaded>());
  // Activation is transient; Back/Forward and reload don't recover it from history.
  const [activation,setActivation]=useState<{id:string;play:boolean}|null>(null);
  const userPaused=useRef(false);
  const discardStart=()=>setActivation(null);
  const reload:EventChange=(id,fromPicker)=>{
    if(id){const next=eventStartRequest(id,!!fromPicker,userPaused.current,!reducedMotion()&&!document.hidden);
      userPaused.current=next.paused;setActivation(next.activation);}
    else discardStart();
    request.cancel();setLoaded(null);setEventChange(v=>v+1);
  };
  useEffect(()=>{const raw=window.location.search;let active=true;setManifestError(null);
    const current=()=>active&&window.location.search===raw;
    void request.run(signal=>loadFirst(raw,signal)).then(l=>{if(!l||!current())return;
      // A routed link (plain, or a repaired step) is rewritten in place before the screen reads it (URL repair: replace).
      if(l.search!==raw)window.history.replaceState(window.history.state,"",`${window.location.pathname}${l.search}${window.location.hash}`);
      setLoaded(l);}).catch(error=>{if(current()){discardStart();setManifestError(message(error));}});
    return()=>{active=false;request.cancel();};},[manifestAttempt,eventChange,request]);
  useEffect(()=>{
    const hide=()=>{if(document.hidden)setActivation(a=>a?.play?{...a,play:false}:a);};
    document.addEventListener("visibilitychange",hide);return()=>document.removeEventListener("visibilitychange",hide);
  },[]);
  // Back/Forward into or out of All events, or onto another event, reloads and remounts; within one event, or within All events, the screen restores.
  // A step restored this way takes focus once its panel mounts.
  useEffect(()=>{
    const restore=()=>{const search=window.location.search,events=isEventsView(search);
      discardStart();
      if(!loaded||events!==(loaded.manifest===null)||!events&&parseEvent(search,loaded.index).entry!==loaded.entry){
        stepFocus.step=stepId(new URLSearchParams(search).get("step"));reload();}};
    window.addEventListener("popstate",restore);return()=>window.removeEventListener("popstate",restore);},[loaded]);
  useEffect(()=>{if(eventChange && loaded?.manifest===null)focusDestination();},[loaded,eventChange]);
  if(!loaded)return <main className="story story--loading"><div><h1 className="story-title">Pacific station records</h1>
    <p className="story-small">Descriptive records, not validated arrival times and not when a warning was issued.</p>
    {manifestError?<div role="alert" className="story-alert"><p>{manifestError}</p>
      <button type="button" onClick={()=>setManifestAttempt(v=>v+1)}>Retry verified bundle</button></div>
      :<p role="status" className="story-small">Loading descriptive station metadata…</p>}</div></main>;
  // Opening an event or All events pushes a URL; this loads it like Back/Forward onto another event does.
  const key=`${manifestAttempt}:${eventChange}`;
  return loaded.manifest===null?<EventsDemo key={key} {...loaded} onLeave={reload}/>:<LoadedDemo key={key} {...loaded} manifest={loaded.manifest} onEventChange={reload}
    focusOnEntry={eventChange>0} startPlayback={activation?.id===loaded.entry.event_id?activation.play:undefined} discardStart={discardStart} onUserPause={paused=>{userPaused.current=paused;}}/>;
}
type EventsScreen={entry:EventEntry}&EventsState;
/** All events: the selected event, order, filter and guided step are the URL (a pick, an order or a filter pushes and keeps the step; the lens settling
 * replaces). Back/Forward within All events restores them without writing; leaving it is DemoApp's. Opening an event pushes that event's Map view
 * and hands over; a step on an event's views (Next from 0, Back from 9) does the same with that step's link. */
export function EventsDemo({index,entry,basemap,issues:eventIssues,onLeave}:{index:EventsIndex;entry:EventEntry;basemap:Coastline;issues:string[];onLeave:EventChange}) {
  const [screen,setScreen]=useState<EventsScreen>(()=>({entry,...parseEventsState(window.location.search).state}));
  const [issues,setIssues]=useState(()=>[...eventIssues,...parseEventsState(window.location.search).issues]);
  const [restoreKey,setRestoreKey]=useState(0);
  const href=(s:EventsScreen)=>`${window.location.pathname}${eventsSearch(s.entry.event_id===index.default_event_id?null:s.entry.event_id,s)}${window.location.hash}`;
  const go=(history:"push"|"replace",url:string,step:StoryNav["step"]="explore")=>
    window.history[history==="push"?"pushState":"replaceState"](entryFor(window.history.state,step,history),"",url);
  // The link as read: a repaired one is rewritten in place.
  useEffect(()=>go("replace",href(screen),screen.step),[]);
  useEffect(()=>{const restore=()=>{const search=window.location.search;if(!isEventsView(search))return;
    const e=parseEvent(search,index),s=parseEventsState(search);stepFocus.step=s.state.step??null;
    setScreen({entry:e.entry,...s.state});setIssues([...e.issues,...s.issues]);setRestoreKey(k=>k+1);};
    window.addEventListener("popstate",restore);return()=>window.removeEventListener("popstate",restore);},[]);
  const write=(next:EventsScreen,history:"push"|"replace")=>{setScreen(next);go(history,href(next),next.step);};
  /** The tour controls, through the story's reducer (one navigation contract). */
  const onStep=(type:Parameters<EventsViewProps["onStep"]>[0])=>{
    const r=reduce({step:screen.step??"explore",from:screen.from??null,t:0,compare:false,at:null,z:1,a:"",b:null},{type},
      {motionOK:false,stationIds:[],prevEntryStep:historyPrev()});
    if(r.history==="back"){window.history.back();return;}
    if(r.history==="none")return;
    const id=typeof r.nav.step==="number"?r.nav.step:null,base={entry:screen.entry,order:screen.order,has:screen.has};
    if(id!==null&&STEPS[id].view!=="events"){stepFocus.step=id;go(r.history,`${window.location.pathname}${stepSearch(id,index,screen.entry)}${window.location.hash}`,id);onLeave();return;}
    if(id!==null){
      stepFocus.step=id;
      const start=type==="startTour"?stepSearch(id,index,screen.entry):null;
      write(start?{entry:parseEvent(start,index).entry,...parseEventsState(start).state}:{...base,step:id as 0|9},r.history);
    }
    else{write({...base,from:r.nav.from as 0|9},r.history);focusSoon(".story-focus-panel");}
  };
  return <EventsView events={index.events} selected={screen.entry} order={screen.order} has={screen.has} step={screen.step} from={screen.from} basemap={basemap} issues={issues}
    onDismissIssues={()=>setIssues([])} restoreKey={restoreKey} onSelect={(id,history)=>{const e=index.events.find(x=>x.event_id===id);if(e&&e!==screen.entry)write({...screen,entry:e},history);}}
    onOrder={order=>write({...screen,order},"push")} onHas={has=>write({...screen,has},"push")} onStep={onStep}
    onOpen={(id,fromPicker)=>{const next=index.events.find(e=>e.event_id===id);if(!next)return;
      go("push",`${window.location.pathname}${localOpen(openSearch(next,index),id)}${window.location.hash}`);onLeave(id,fromPicker);}}/>;
}
export function LoadedDemo({index,entry,manifest,issues:eventIssues,onEventChange,focusOnEntry,startPlayback,discardStart,onUserPause}:{
  index:EventsIndex;entry:EventEntry;manifest:ViewManifest;issues:string[];onEventChange:EventChange;
  focusOnEntry?:boolean;startPlayback?:boolean;discardStart?:()=>void;onUserPause?:(paused:boolean)=>void;
}) {
  const [initial]=useState(()=>parseState(window.location.search,manifest));
  const canSimulate=availableSimulation(entry.event_id);
  const readSimulation=()=>canSimulate&&simulationFromEntry(window.location.search,entry.event_id,window.history.state);
  const [simulationMode,setSimulationMode]=useState(readSimulation);
  const simulationLevel=useRef<number|null>(null);
  const localHistory=canSimulate?simulationHistory(entry.event_id,simulationMode):{};
  const onSimulationMode=(active:boolean)=>{
    discardStart?.();
    setSimulationMode(active);
    window.history.replaceState({...window.history.state,...simulationHistory(entry.event_id,active)},"");
  };
  // The guided steps belong to their event; the URL omits the default event.
  const event=entry.event_id===index.default_event_id?null:entry.event_id;
  const [story,setStory]=useState<StoryParams>(()=>parseStoryParams(window.location.search,entry.event_id).params);const storyRef=useRef(story);storyRef.current=story;
  // Bumped on browser Back/Forward so the views restore the lens and clock without writing history.
  const [restoreKey,setRestoreKey]=useState(0);
  const stations:readonly AnyStation[]=manifest.stations;
  const href=(next:DemoState,s:StoryParams)=>`${window.location.pathname}${serializeState(next,s,event,stations.length>0)}${window.location.hash}`;
  const [state,setState]=useState<DemoState>(initial.state);const stateRef=useRef(state);stateRef.current=state;
  const [issues,setIssues]=useState(()=>[...eventIssues,...initial.issues,...parseStoryParams(window.location.search,entry.event_id).issues]);
  const [geometry,setGeometry]=useState<StageGeometry|null>(null),[geometryError,setGeometryError]=useState<string|null>(null);
  const pendingFocus=useRef(focusOnEntry);
  useEffect(()=>{
    if(!pendingFocus.current||state.view==="story"&&!geometry&&!geometryError)return;
    pendingFocus.current=false;
    focusDestination();
  },[state.view,geometry,geometryError,restoreKey]);
  const [geometryAttempt,setGeometryAttempt]=useState(0),[basemap,setBasemap]=useState<Coastline|null>(null);
  const [chunks,setChunks]=useState<Record<string,AnySelection>>({});const cache=useRef(new Map<string,StationRecords|SliceRecords>());
  /** A station and its records, paired by the bundle's schema (stations and records come from the same manifest). */
  const pick=(station:AnyStation,status:AnySelection["status"],records:StationRecords|SliceRecords|null,error:string|null)=>({station,status,records,error}) as AnySelection;
  const [stationAttempt,setStationAttempt]=useState(0);
  const [evidenceId,setEvidenceId]=useState<string|null>(null);const evidenceTrigger=useRef<HTMLElement|null>(null);
  // The hash-verified map layers (published contours, 1:50m coastline), loaded once for every view; views keep working without them.
  const [layers,setLayers]=useState<StoryLayers|null>(null),[layersError,setLayersError]=useState<string|null>(null);
  const [layersAttempt,setLayersAttempt]=useState(0);
  // An event without listed contours (layers: null) loads none and is not an error.
  useEffect(()=>{if(!entry.layers)return;const request=new LatestRequest<StoryLayers>();setLayersError(null);
    void request.run(signal=>loadLayers(entry,signal)).then(l=>{if(l)setLayers(l);}).catch(error=>setLayersError(message(error)));
    return()=>request.cancel();},[entry,layersAttempt]);
  const layersPending=!entry.layers||layers||layersError?null:layersAttempt?"retrying" as const:"loading" as const;
  // The hash-verified reported-times file the index pins (none for some events: null; undefined while it loads); a file that fails any check
  // leaves the event without its marks.
  const [arrivals,setArrivals]=useState<StoryArrivals|"rejected"|null|undefined>(undefined);
  useEffect(()=>{const request=new LatestRequest<StoryArrivals|null>();
    void request.run(signal=>loadArrivals(entry,signal)).then(a=>{if(a!==undefined)setArrivals(a);}).catch(()=>setArrivals("rejected"));
    return()=>request.cancel();},[entry]);
  // The map: the bundle's geometry and, without listed contours, the basemap, both verified (loadMap); a basemap loaded as a fallback stays on Retry map.
  useEffect(()=>{const request=new LatestRequest<[StageGeometry,Coastline|null]>();setGeometryError(null);
    void request.run(signal=>loadMap(index,entry,manifest,signal))
      .then(g=>{if(g){setGeometry(g[0]);if(g[1])setBasemap(g[1]);}}).catch(error=>setGeometryError(message(error)));return()=>request.cancel();},[manifest,geometryAttempt]);
  // A listed layers bundle that fails leaves the map on the basemap, so it keeps a coastline.
  // ponytail: a failed fallback leaves the records bundle's own coastline; the next layers failure (after Retry contours) asks again.
  useEffect(()=>{if(!layersError||basemap)return;const request=new LatestRequest<Coastline|null>();
    void request.run(signal=>basemapFor(index,entry,true,signal)).then(b=>{if(b)setBasemap(b);}).catch(()=>undefined);return()=>request.cancel();},[layersError]);
  useEffect(()=>{
    if(manifest.schema_version===null)return; // no stations to load
    const ids=[...new Set([state.selectedStationId,...(state.pinnedStationId?[state.pinnedStationId]:[])])];
    const controller=new AbortController();let active=true;
    for(const id of ids){const station=stations.find(s=>s.station_id===id)!;const cached=cache.current.get(id);
      if(cached){setChunks(c=>({...c,[id]:pick(station,"ready",cached,null)}));continue;}
      setChunks(c=>({...c,[id]:pick(station,"loading",null,null)}));
      void loadStation(manifest,id,controller.signal).then(records=>{controller.signal.throwIfAborted();
        if(!active)return;cache.current.set(id,records);setChunks(c=>({...c,[id]:pick(station,"ready",records,null)}));})
        .catch(error=>{if(active&&!controller.signal.aborted)setChunks(c=>({...c,[id]:pick(station,"error",null,message(error))}));});
    }
    return()=>{active=false;controller.abort();};
  },[manifest,state.selectedStationId,state.pinnedStationId,stationAttempt]);
  useEffect(()=>{const restore=()=>{const {entry:next,issues:eventParsed}=parseEvent(window.location.search,index);
    if(next!==entry||isEventsView(window.location.search))return; // another event or All events: DemoApp reloads and remounts
    const parsed=parseState(window.location.search,manifest),storyParsed=parseStoryParams(window.location.search,entry.event_id);
    // A view change remounts the view: a restored step takes focus as its panel mounts.
    if(parsed.state.view!==stateRef.current.view){
      pendingFocus.current=true;
      if(typeof storyParsed.params.step==="number")stepFocus.step=storyParsed.params.step;
    }
    setState(parsed.state);setStory(storyParsed.params);setIssues([...eventParsed,...parsed.issues,...storyParsed.issues]);
    setSimulationMode(readSimulation());
    setEvidenceId(null);setRestoreKey(k=>k+1);};
    window.addEventListener("popstate",restore);return()=>window.removeEventListener("popstate",restore);},[manifest]);
  // A reload keeps history.state: keep the previous step it records so story Back can still go back, not duplicate.
  useEffect(()=>{window.history.replaceState({step:story.step,prev:keptPrev(window.history.state,story.step),...localHistory},"",href(initial.state,story));},[initial]);
  /** The one history writer: state + story fields → URL and entry ({step, prev} lets story Back use history.back()). */
  const write=(next:DemoState,params:StoryParams,history:"push"|"replace")=>{
    stateRef.current=next;storyRef.current=params;setState(next);setStory(params);
    window.history[history==="push"?"pushState":"replaceState"]({...entryFor(window.history.state,params.step,history),...localHistory},"",href(next,params));
  };
  /** A change made from a view's live screen: on a view switch the entry left keeps that moment (replace), then push. */
  const onState=(patch:Partial<DemoState>,live:StoryNav)=>{const {a,b,...params}=live;const here={...stateRef.current,selectedStationId:a,pinnedStationId:b};
    discardStart?.();
    const switching=!!patch.view&&patch.view!==here.view;if(switching)write(here,params,"replace");
    setIssues([]);setEvidenceId(null);write({...here,...patch},params,"push");
    // The pressed switch button unmounts with the old view: keep keyboard focus on the switch in the new one.
    if(switching)window.setTimeout(()=>document.querySelector<HTMLElement>('.story-views [aria-pressed="true"]')?.focus({preventScroll:true}),0);};
  /** Leaving this event's views from the live screen: the entry left keeps this moment (replace), then one push opens `search`; DemoApp loads it. */
  const leave=(search:string,live:StoryNav,id?:string)=>{const {a,b,...params}=live;write({...stateRef.current,selectedStationId:a,pinnedStationId:b},params,"replace");
    window.history.pushState(entryFor(window.history.state,"explore","push"),"",`${window.location.pathname}${search}${window.location.hash}`);
    if(id)onEventChange(id,true);else onEventChange();};
  /** Another event, on its own defaults. */
  const onEvent=(id:string,live:StoryNav)=>{const next=index.events.find(e=>e.event_id===id);if(next&&next!==entry)leave(localOpen(openSearch(next,index),id),live,id);};
  /** All events, with this event under the lens, in date order, unfiltered. */
  const onAllEvents=(live:StoryNav)=>leave(eventsSearch(event,{order:"date",has:null}),live);
  /** Applies a navigation result (push/replace/back/none) from story/nav.ts. A step entered in another view of this event is written there (its view,
   * and step 7's order); a step on another event or on All events is one push (Next) or replace (Back) of that step's own link, which DemoApp then loads. */
  const writeNav=(r:NavResult)=>{
    if(r.history==="back"){window.history.back();return;}
    if(r.before){const {a,b,...before}=r.before;write({...stateRef.current,selectedStationId:a,pinnedStationId:b},before,"replace");}
    const {a,b,...params}=r.nav;let next:DemoState={...stateRef.current,selectedStationId:a,pinnedStationId:b};
    const s=r.entered&&typeof params.step==="number"?STEPS[params.step]:null;
    if(s&&r.history!=="none"){
      if(s.view==="events"||s.event!==entry.event_id){stepFocus.step=s.id;
        window.history[r.history==="push"?"pushState":"replaceState"](entryFor(window.history.state,s.id,r.history),"",
          `${window.location.pathname}${stepSearch(s.id,index,entry)}${window.location.hash}`);
        onEventChange();return;}
      if(s.view!==next.view)stepFocus.step=s.id;
      next={...next,view:s.view,...(s.sort?{sort:s.sort}:{})};
    }
    if(r.history==="none"){stateRef.current=next;storyRef.current=params;setState(next);setStory(params);return;}
    write(next,params,r.history);
  };
  const selection=(id:string):AnySelection|null=>{const station=stations.find(s=>s.station_id===id);return chunks[id]??(station?pick(station,"loading",null,null):null);};
  const openEvidence=(id:string)=>{discardStart?.();evidenceTrigger.current=document.activeElement instanceof HTMLElement?document.activeElement:null;setEvidenceId(id);};
  // A timeout, not an animation frame, so focus still returns in a hidden tab.
  const closeEvidence=()=>{setEvidenceId(null);window.setTimeout(()=>evidenceTrigger.current?.focus({preventScroll:true}),0);};
  const inspected=evidenceId?selection(evidenceId):null;
  const props:StoryViewProps={manifest,geometry,geometryError,basemap,state,selected:selection(state.selectedStationId),
    pinned:state.pinnedStationId?selection(state.pinnedStationId):null,onOpenEvidence:openEvidence,onRetryStation:()=>setStationAttempt(v=>v+1),
    onRetryGeometry:()=>setGeometryAttempt(v=>v+1),layers,layersError,layersPending,onRetryLayers:()=>setLayersAttempt(v=>v+1),arrivals,params:story,onNav:writeNav,
    restoreKey,evidenceOpen:evidenceId!==null,issues,onDismissIssues:()=>setIssues([]),onState,entry,events:index.events,onEvent,onAllEvents,simulationMode,onSimulationMode,
    simulationLevel,startPlayback,discardStart,onUserPause};
  // Compare needs a station: an event without records gets a plain note there. Map and Reported times still open.
  const recordsOnly=!stations.length&&state.view==="paired";
  return <>{recordsOnly?<NoRecordsPage key={`none-${state.view}`} {...props}/>:state.view==="paired"?<PairedView key="paired" {...props}/>:state.view==="times"?<ArrivalsView key="times" {...props}/>
    :<StoryView key={state.view} {...props}/>}
    {inspected?.records&&(isSlice(inspected)?manifest.schema_version==="2"&&<SliceEvidencePanel manifest={manifest} station={inspected.station}
      records={inspected.records} onClose={closeEvidence}/>:manifest.schema_version==="1"&&<EvidencePanel manifest={manifest} station={inspected.station}
      records={inspected.records} windowId={state.windowId} productKey={state.productKey} onClose={closeEvidence}/>)}</>;
}
