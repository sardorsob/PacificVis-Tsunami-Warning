# Keep exact TypeScript and HTML template lines for the pinned build.
# ruff: noqa: E501
"""Adapt unavailable data bindings in an isolated copy only."""

import sys
from pathlib import Path

src = Path(sys.argv[1]) / "app/src/demos"
out = Path(__file__).resolve().parent / "app/src/demos"


def read(f):
    return (src / f).read_text()


def write(f, s):
    (out / f).write_text(s)


def replace(s, a, b, x):
    return s[: s.index(a)] + x + s[s.index(b, s.index(a)) :]


s = read("DemoApp.tsx")
s = 'import { index as reviewed, coast } from "./publicData";\n' + s
s = s.replace("const index=await loadIndex(signal,request),", "const index=reviewed,").replace(
    "basemap:await loadBasemap(index,signal,request)", "basemap:coast"
)
s = replace(s, "  index.basemap&&", "/** The map when", "  Promise.resolve(coast);\n")
s = s.replace(
    "const readSimulation=()=>canSimulate&&simulationFromEntry(window.location.search,entry.event_id,window.history.state);",
    "const readSimulation=()=>canSimulate;",
)
s = s.replace(
    "const simulationLevel=useRef<number|null>(null);",
    'const simulationLevel=useRef<number|null>(new URLSearchParams(location.search).has("t") ? Math.round(parseStoryParams(location.search,entry.event_id).params.t * 6) : null);',
)
s = s.replace(
    "document.querySelector<HTMLElement>('.story-views [aria-pressed=\"true\"]')?.focus({preventScroll:true})",
    "document.querySelector<HTMLElement>('.story-views [aria-pressed=\"true\"]')?.focus({preventScroll:true}) ?? undefined",
)
s = s.replace(
    "if(switching)window.setTimeout(()=>document.querySelector<HTMLElement>('.story-views [aria-pressed=\"true\"]')?.focus({preventScroll:true}) ?? undefined,0);",
    "if(switching)window.setTimeout(()=>{document.querySelector<HTMLElement>('.story-views [aria-pressed=\"true\"]')?.focus({preventScroll:true});focusDestination();},0);",
)
s = s.replace("Loading descriptive station metadata…", "Loading event locations…")
write("DemoApp.tsx", s)
s = read("state.ts").replace(
    '["date","magnitude","reports"],HAS_VALUES:readonly string[]=["records","contours","pairs","ncei"]',
    '["date"],HAS_VALUES:readonly string[]=[]',
)
s = s.replace(
    "  if(![...q.keys()].length)",
    """  if ((q.has("step") && q.get("step")!=="explore") || q.has("from")) {
    q.delete("step");q.delete("from");
    if(!q.has("view")||q.get("view")==="story")q.set("view","explore");
    return {search:"?"+q,issues:["The guided story requires station records unavailable in this edition."]};
  }
  if(![...q.keys()].length)""",
)
write("state.ts", s)
s = read("story/ViewSwitch.tsx")
s = replace(
    s,
    "export const eventOption",
    "/** Every listed event",
    """export const eventOption = (e:EventEntry) => e.label+" · "+utcDate(e.origin_time_utc);
export const eventAvailability = (e:EventEntry) => calculatedTravel(e.event_id) ? "Travel estimate" : "Depth only";
""",
)
s = s.replace("ViewSwitch({ view, onView }: {", "ViewSwitch({ view, onView, entry }: { entry: EventEntry;").replace(
    "{(Object.keys(LABEL) as (keyof typeof LABEL)[]).map", '{!!entry.records && (["story","paired"] as const).map'
)
s = 'import {AtlasTools, CompareEvents} from "./AtlasTools";\n' + s.replace(
    "onView, entry }: {", "onView, entry, pause }: { pause?: () => void;"
).replace("  </nav>", "    <AtlasTools entry={entry} pause={pause}/>\n  </nav>")
s = s.replace('paired: "Compare"', 'paired: "Compare records"').replace(
    "    <AtlasTools entry={entry}", """    <CompareEvents entry={entry} pause={pause}/>
    <button type="button" aria-pressed={view==="times"} onClick={()=>onView("times")}>Reported times</button>
    <AtlasTools entry={entry}"""
).replace('!!entry.records && (["story","paired"] as const).map', '(entry.records ? (["story","paired"] as const) : (["story"] as const)).map')
write("story/ViewSwitch.tsx", s)
s = 'import {source} from "../publicData";\n' + read("story/EventsView.tsx")
s = replace(
    s,
    "/** The index",
    "const ORDERS:",
    """const shortCounts = (entry:EventEntry) => {
  const e=source(entry.event_id);
  if(e.family==="depth")return "Two depth grids · no wave or timing data";
  return [e.family==="point"?"Earthquake only":e.family==="component"?"Single component":"Travel time",
    e.modes.length+" grid comparison"+(e.modes.length===1?"":"s")].join(" · ");
};
""",
)
s = replace(
    s,
    "const FILTERS:",
    "/** Date is",
    """const FILTERS:Record<EventsHas,[string,(e:EventEntry)=>boolean]>={
  records:["With station records",()=>false],contours:["With NOAA contours",()=>false],
  pairs:["With estimate–reported pairs",()=>false],ncei:["With NCEI reported times",()=>false]};
""",
)
s = replace(
    s, "  const key = (e: EventEntry)", "export const shownEvents", "  return [...events];\n}\n"
)
s = replace(
    s, '    <div className="ladder-sort"', '    <p className="story-small">{`${rows.length}',
    """    {events.some(e=>e.records) && <label className="story-event events-filter"><span>Show</span>
      <select aria-label="Show" value={has ?? ""} onChange={e => onHas(e.target.value ? "records" : null)}>
        <option value="">All events</option><option value="records">With station records</option>
      </select></label>}
""",
)
s = s.replace("has={props.has}", 'has={props.has==="records" && events.some(e=>e.records) ? "records" : null}')
s = (
    s.replace(" · M${magnitudeText(e.magnitude)}", "")
    .replace(" · M${magnitudeText(selected.magnitude)}", "")
    .replace("<HourStrip perHour={e.counts!.reported_per_hour}/>", "")
)
s = replace(
    s,
    "  const openLabel =",
    "  const head =",
    '  const openLabel = availability==="Depth only" || reducedMotion() ? "View map" : "Play travel estimate";\n',
)
s = replace(
    s,
    "      <p>{countsLine(c)}",
    "  </>;",
    """      <p>{shortCounts(selected)}</p><p>{source(selected.event_id).utc} · USGS</p></section>
    <section className="story-arm" style={armBox(L.support)} aria-label="Reading the map"><h2 className="story-arm__h">Reading the map</h2>
      <p>Travel estimates show how long a wave could take to reach a place. They do not show warning times or wave heights.</p></section>
""",
)
s = (
    s.replace("Pacific · ${events[0]", "Tsunami Propagation Explorer · ${events[0]")
    .replace("Listed for this earthquake", "Selected earthquake")
    .replace("{lead}{arms}{panel}{column}", "{lead}{panel}{arms}{column}")
    .replace("NTWC · NCEI. Equal Earth", "USGS ComCat. Equal Earth")
    .replace(
        "Internal descriptive evidence only.", '{import.meta.env.MODE === "static" && <><a href="https://sardorsob.github.io/Tsunami-Propagation/" target="_blank" rel="noopener noreferrer">Field guide ↗</a> · <a href="/events/">Event directory</a> · </>}<a href="/credits.html">Sources and limitations</a>'
    )
)
s = replace(s, "  const lead = stepNow", "  // The action", """  const lead = <><p className="story-small">Historical maps only. Never use it for warnings or evacuation decisions.</p>
    <div className="atlas-actions"><AtlasTools entry={selected} overview/><a className="project-github" href="https://github.com/sardorsob/Tsunami-Propagation" target="_blank" rel="noopener noreferrer" aria-label="GitHub (opens in a new tab)">GitHub ↗</a></div></>;
""")
s = s.replace("{openLabel}</button>", "{openLabel}</button><CompareEvents entry={selected} home/>")
write("story/EventsView.tsx", 'import {AtlasTools, CompareEvents} from "./AtlasTools";\n' + s)
s = read("story/StoryView.tsx")
s = s.replace(
    "  const modelMap = simulating || grid.active;",
    "  const regional=regionalMeta(eventId);\n  const modelMap = !!regional || simulating || grid.active;",
)
s = replace(s, "  const regional = simulating", "  const gridTrigger =", "")
s = s.replace(
    "const bar = grid.active ?",
    """const bar = regional ? <section className="story-panel story-clockbar" style={L.bar ?? undefined}>
    <div className="story-clockbar__read"><b>Depth only</b><span>No wave or travel times</span></div>{gridTrigger}</section> : grid.active ?""",
)
s = s.replace(
    "  const simHead = grid.active ?",
    '  const simHead = regional ? <h1 className="story-title">Regional depths</h1> : grid.active ?',
)
s = s.replace(
    "const simLegend = !grid.active ?",
    """const simLegend = regional ? <div className="story-sim-legend"><p>Compare offshore depths from ETOPO and GEBCO. No regional wave fields are included.</p></div> : !grid.active ?""",
)
s = s.replace(" · M${magnitudeText(entry.magnitude)}", "").replace("<ViewSwitch view=", "<ViewSwitch entry={entry} pause={() => { if (simulating ? simulation.playing : clock.playing) toggleRef.current(); }} view=")
s = replace(s, "  const tour = lead ?", "  const pick = (id: string)", "  const tour = null;\n")
s = s.replace(
    "const simulationSwitch = simulationAvailable && <SimulationSwitch travel={travel} active={simulating} onChange={changeSimulation}/>;",
    "const simulationSwitch = null;",
)
s = s.replace(
    'const mapCredit = <p className="story-credits">{terrain} Equal Earth, 160° W.</p>;',
    """const mapCredit = <p className="story-credits">{terrain} Equal Earth, 160° W. Historical use only. <a href="/credits.html">Sources and limitations</a></p>;""",
)
s = s.replace(
    "if (grid.active) return;\n    if (simulating)",
    "if (grid.active || regional) return;\n    if (simulating)",
)
s = s.replace(
    "aria-label={(grid.active && scenario ?",
    'aria-label={regional ? "Regional depth comparison location. Drag or use arrows to move the map, + and − to zoom." : (grid.active && scenario ?',
)
write("story/StoryView.tsx", s)
s = read("story/Simulation.tsx")
s = 'import {pointScope,componentClock} from "./gridPair";\n' + s
s = s.replace(
    '  if (travel) return <div className="story-sim-legend story-travel-key">',
    """  if (travel) return <div className="story-sim-legend story-travel-key">
    {pointScope(eventId) && <p>{pointScope(eventId)}</p>}
    {componentClock(eventId) && <p>{componentClock(eventId)} · Single component only. Other shocks excluded.</p>}""",
)
s = s.replace("Local experiment", "Independent model · 40 km display")
write("story/Simulation.tsx", s)
write(
    "story/ReplayDetails.tsx",
    "export function ReplayDetails(_: {display:unknown;t:number}) {return null;}\n",
)
write(
    "story/RecoveredEvidence.tsx",
    "export function RecoveredEvidence(_: {eventId:string}) {return null;}\n",
)
s = (
    read("story/ArrivalsView.tsx")
    .replace(
        "This event has no reported-times file, so there are no published estimates or reported times to list.",
        "Reported times and published contours are unavailable in this edition. Choose Map for the available comparison.",
    )
    .replace(
        "internal descriptive evidence only. The ladder uses NTWC and NCEI source records;\n      nothing here is a model output or a prediction.",
        "Station reports are not included.",
    )
    .replace("disabled={clockOff}", "disabled={true}")
)
write("story/ArrivalsView.tsx", s)
s = read("story/PairedView.tsx").replace(
    "Map and Reported times show this event's reported times.",
    "Choose Map for the available comparison.",
)
write("story/PairedView.tsx", s)

s = (
    (out / "DemoApp.tsx")
    .read_text()
    .replace("loadStation,loadViewManifest", "loadStation,noRecordsView")
    .replace("await loadViewManifest(entry,signal,request)", "noRecordsView(entry)")
    .replace(
        "loadGeometry(manifest,entry,signal,request)",
        "Promise.resolve<StageGeometry>({points:[{id:entry.event_id,x:entry.x!,y:entry.y!}],coastline:[]})",
    )
)
s = replace(
    s,
    "  // An event without listed contours",
    "  // The map:",
    "  const layersPending=null, arrivals=null;\n",
)
s = replace(
    s,
    "  useEffect(()=>{\n    if(manifest.schema_version===null)",
    "  useEffect(()=>{const restore=",
    "",
)
write("DemoApp.tsx", s)
write(
    "placeNames.ts",
    replace(
        read("placeNames.ts"),
        "const stationNames",
        "const regions",
        "const stationNames=new Map<string,string>();\n",
    ),
)
write(
    "story/steps.ts",
    replace(
        read("story/steps.ts"),
        "/** A sentence",
        "export const stepBody",
        """export const STEPS:readonly StoryStep[]=Array.from({length:10},(_,i):StoryStep=>({
 id:i as StepId,event:null,view:"events",title:"Station records unavailable",body:"Guided steps require station records.",t:0,play:null,lens:{point:"epicentre"},compare:false,b:null
}));
""",
    ),
)
write(
    "story/arrivals.ts",
    replace(read("story/arrivals.ts"), "const INPUTS", "const TOP", "const INPUTS:string[]=[];\n"),
)
write(
    "story/StoryView.tsx",
    replace(
        (out / "story/StoryView.tsx").read_text(),
        "    {stepNow.id === 8 && stationIds",
        "    {canPlayStep",
        "",
    ),
)
s = (out / "story/Simulation.tsx").read_text()
s = s.replace(
    "    <p><b>Two estimates, not observations.</b></p>",
    """    <p><b>Two estimates, not observations.</b></p>
    {pointScope(eventId) && <p>{pointScope(eventId)}</p>}
    {componentClock(eventId) && <p>{componentClock(eventId)} · Single component only. Other shocks excluded.</p>}""",
)
s = s.replace(
    "  useEffect(() => { if (savedLevel)",
    """  // There is no station clock in this edition. Bind the paused model to the time in a shared map link.
  useEffect(() => {
    if (!active || !ready || playing) return;
    const url = new URL(location.href);
    if (Math.round(Number(url.searchParams.get("t")) * 6) === level) return;
    url.searchParams.set("t", String(level/6));
    history.replaceState(history.state,"",url);
  }, [active, ready, playing, level]);
  useEffect(() => { if (savedLevel)""",
)
write("story/Simulation.tsx", s)
s = (
    (out / "DemoApp.tsx")
    .read_text()
    .replace(
        "serializeState(next,s,event,stations.length>0)",
        "serializeState(next,canSimulate && simulationLevel.current!==null ? {...s,t:simulationLevel.current/6}:s,event,stations.length>0)",
    )
)
s = s.replace(
    "    setState(parsed.state);setStory(storyParsed.params);",
    "    if(canSimulate)simulationLevel.current=Math.round(storyParsed.params.t*6);\n    setState(parsed.state);setStory(storyParsed.params);",
)
write("DemoApp.tsx", s)
s = (
    (out / "story/StoryView.tsx")
    .read_text()
    .replace(
        "restoreSeen.current = props.restoreKey; simulation.stop();",
        "restoreSeen.current = props.restoreKey; if(simulating)simulation.seek(Math.round(nav.t * 6)); else simulation.stop();",
    )
)
s = s.replace(
    'travel ? "Estimated travel time" : "Modeled tsunami spread"',
    'grid.point ? "Point estimates" : component ? "Component estimates" : "Estimated travel time"',
)
write("story/StoryView.tsx", s)
