# Keep exact TypeScript and HTML template lines for the pinned build.
# ruff: noqa: E501
import sys
from pathlib import Path

base = Path(__file__).parent
src = Path(sys.argv[1]) / "app/src/demos"
out = base / "app/src/demos"
# Run after adapt.py on the isolated copy
f = out / "DemoApp.tsx"
s = (
    'import {stationsIndex,points,stationManifest,loadTrace} from "./stationData";\n'
    + f.read_text()
)
s = (
    s.replace("const index=reviewed,", "const index=await stationsIndex(reviewed,signal),")
    .replace("manifest:noRecordsView(entry)", "manifest:stationManifest(entry)")
    .replace("y:entry.y!}]", "y:entry.y!},...points(entry.event_id)]")
)
original = (src / "DemoApp.tsx").read_text()
start = "  useEffect(()=>{\n    if(manifest.schema_version===null)"
end = "  useEffect(()=>{const restore=()=>{const {entry:next"
effect = original[original.index(start) : original.index(end, original.index(start))].replace(
    "loadStation(manifest", "loadTrace(manifest"
)
effect = effect.replace(
    "if(manifest.schema_version===null)return;",
    'if(manifest.schema_version===null||state.view==="times")return;',
).replace(
    "state.pinnedStationId?[state.pinnedStationId]",
    '(state.view==="paired"||story.compare)&&state.pinnedStationId?[state.pinnedStationId]',
).replace("[manifest,state.selectedStationId", "[manifest,state.view,story.compare,state.selectedStationId")
s = s.replace(end, effect + end)
s = s.replace(
    "const readSimulation=()=>canSimulate;",
    """const canSwitch=canSimulate||!!manifest.stations.length;
  const readSimulation=()=>{
    const q=new URLSearchParams(location.search);
    return !manifest.stations.length || (q.get("layer")!=="stations" && (q.has("layer")||!q.has("selected")));
  };""",
)
s = s.replace(
    'window.history.replaceState({...window.history.state,...simulationHistory(entry.event_id,active)},"");',
    """const u=new URL(location.href);
    u.searchParams.set("layer",active?"model":"stations");
    u.searchParams.set("t",String(active&&simulationLevel.current!==null ? simulationLevel.current/6 : storyRef.current.t));
    window.history.replaceState({...window.history.state,...simulationHistory(entry.event_id,active)},"",u);""",
)
s = s.replace(
    "canSimulate && simulationLevel.current!==null",
    'next.view==="story" && simulationMode && canSimulate && simulationLevel.current!==null',
).replace(
    "stations.length>0)}${window.location.hash}",
    'stations.length>0)}${stations.length?"&layer="+(simulationMode?"model":"stations"):""}${window.location.hash}',
)
s = s.replace(
    "if(canSimulate)simulationLevel.current=",
    'if(canSimulate&&readSimulation()&&parsed.state.view==="story")simulationLevel.current=',
)
s = s.replace("const canSwitch=canSimulate||!!manifest.stations.length;", "")
f.write_text(s)
f = out / "state.ts"
s = 'import {hasRecords} from "./stationData";\n' + f.read_text()
s = (
    s.replace('["event","view","selected"', '["event","view","layer","selected"')
    .replace("HAS_VALUES:readonly string[]=[]", 'HAS_VALUES:readonly string[]=["records"]')
    .replace("if(HAS_VALUES.includes(has))", "if(hasRecords()&&HAS_VALUES.includes(has))")
)
f.write_text(s)
f = out / "story/EventsView.tsx"
s = f.read_text().replace('"With station records",()=>false', '"With station records",e=>!!e.records')
s = (
    s.replace(
        "  const e=source(entry.event_id);",
        '  const e=source(entry.event_id);\n  const extra=entry.records?" · NOAA CO-OPS records":"";',
    )
    .replace(
        'Two depth grids · no wave or timing data";',
        'Two depth grids · no wave or timing data"+extra;',
    )
    .replace('].join(" · ");', '].join(" · ")+extra;', 1)
)
f.write_text(s)
f = out / "story/StoryView.tsx"
s = f.read_text().replace(
    "const regional=regionalMeta(eventId);",
    "const depth=regionalMeta(eventId);\n  const regional=props.simulationMode===false ? undefined : depth;",
)
s = s.replace(
    "const simulationSwitch = null;",
    'const simulationSwitch = stations.length ? <div className="story-sim-switch" role="group" aria-label="Map layer">\n    <button type="button" aria-pressed={!!regional||simulating} onClick={()=>changeSimulation(true)}>{depth?"Depth only":"Travel times"}</button>\n    <button type="button" aria-pressed={!regional&&!simulating} onClick={()=>changeSimulation(false)}>Station records</button></div> : null;',
)
s = s.replace("if (active === simulating)", "if (active === (simulating||!!regional))")
s = s.replace(
    "Station reports only. No wave animation is available for this event.",
    "Regional depth grids have no wave playback.",
).replace(
    "reportReplay={!modelMap && !listed}", "reportReplay={!modelMap && !listed && !!reported}"
)
s = s.replace(
    "    {!entry.layers && <p",
    '    {entry.records && <p className="story-small">NOAA CO-OPS · Raw water levels include tides. One-minute data are preliminary. Heights use station-local datums.</p>}\n    {!entry.layers && <p',
)
f.write_text(s)

f = out / "story/StoryView.tsx"
s = f.read_text().replace(
    'const pageTitle = replay ? "Reported times at stations" : undefined;',
    'const pageTitle = stations.length ? "Station records" : undefined;',
)
f.write_text(s)
f = out / "story/Simulation.tsx"
f.write_text(f.read_text().replace("There is no station clock in this edition. ", ""))
f = out / "DemoApp.tsx"
s = f.read_text().replace(
    'useRef<number|null>(new URLSearchParams(location.search).has("t")',
    'useRef<number|null>(simulationMode && initial.state.view==="story" && new URLSearchParams(location.search).has("t")',
)
s = s.replace(
    "const [story,setStory]=useState<StoryParams>(()=>parseStoryParams(window.location.search,entry.event_id).params);",
    """const [story,setStory]=useState<StoryParams>(()=>{
    const params=parseStoryParams(window.location.search,entry.event_id).params;
    if(manifest.stations.length&&simulationMode&&initial.state.view==="story")params.t=0;
    return params;
  });""",
)
f.write_text(s)


for name in ("PairedView", "ArrivalsView"):
    f = out / f"story/{name}.tsx"
    pause = "pause={clock.playing ? toggle : undefined}" if name == "PairedView" else ""
    f.write_text(f.read_text().replace("<ViewSwitch view=", "<ViewSwitch entry={props.entry} " + pause + " view="))

for name in ("PairedView", "ClockColumn"):
    f = out / f"story/{name}.tsx"
    f.write_text(
        f.read_text().replace("Internal descriptive evidence only.", "Historical records only.")
        .replace("{manifest.bundle_id} · internal descriptive evidence only.", "NOAA CO-OPS · Historical water levels.")
    )

# Use the exact pair that painted the visible frame. No second map fetch or clock.
f = out / "story/Simulation.tsx"
s = f.read_text().replace("const { image, status, max,", "const { pair, image, status, max,")
f.write_text(s.replace("return { level, playing, seek,", "return { pair, level, playing, seek,"))

f = out / "story/StoryView.tsx"
s = 'import {LensEvidence} from "./LensEvidence";\n' + f.read_text()
s = s.replace("mag={B_LENS_MAG}", "mag={LENS_MAG}")
s = s.replace(
    '  const L = simulating && layout.mode',
    """  // Reserve a clear inset above the left card, away from the playback bar.
  if(bStation && layout.mode==="wide"){
    layout.bR=Math.min(layout.r, (layout.record.top-48)/2);
    layout.bSlot=[layout.record.left+layout.bR+12,layout.bR+14];
    layout.bArmBottom=layout.armBottom;
  }
  const L = simulating && layout.mode""",
).replace('cine = !modelMap && clock.playing && motionOK && wide && !bStation;', 'cine = false;')
s = s.replace(
    '    </svg>\n    <div className="story-zoom"',
    """      {probing&&probe&&<circle cx={probe[0]} cy={probe[1]} r={8} stroke="white" strokeWidth={2} fill="none" pointerEvents="none"/>}
    </svg>
    <div className="story-zoom"
    """,
)
s = s.replace(
    "  const onPointerDown = (e: PointerEvent<SVGSVGElement>) => {",
    """  const [probe,setProbe]=useState<Pt|null>(null);
  const probing=simulating && !grid.active && !regionalMeta(eventId);
  const inspect=(p:Pt):Pt=>{
    if(bStation && lensAt(p)==="B")return bStation.xy;
    const scale=Math.hypot(p[0]-L.cx,p[1]-L.cy)<=L.r?LENS_MAG:1;
    return toMap(view,L.cx+(p[0]-L.cx)/scale,L.cy+(p[1]-L.cy)/scale);
  };
  const onPointerDown = (e: PointerEvent<SVGSVGElement>) => {
    setProbe(null);""",
).replace(
    "    if (!fingers.current.has(e.pointerId)) return;",
    """    if (!fingers.current.has(e.pointerId)) {
      if(probing && e.pointerType==="mouse" && !e.buttons)setProbe(local(e));
      return;
    }""",
).replace(
    "    if (!d?.moved) { if (d?.g)",
    """    if(d && !d.moved && probing && e.type==="pointerup"){
      const pt=inspect(local(e)), id=capture(pt,reach(view),stations);
      if(id)focusStation(id,true);
      else glide(centreOn(view,pt,L.cx,L.cy),true);
      return;
    }
    if (!d?.moved) { if (d?.g)""",
).replace(
    "onPointerDown={onPointerDown}",
    "onPointerLeave={()=>setProbe(null)} onPointerDown={onPointerDown}",
).replace(
    "  const arms = !modelMap && <Arms",
    """  const arms = probing ? <LensEvidence a={ocean?null:aSel} b={b} origin={origin}
    pair={simulation.pair} point={probe?inspect(probe):centre} hover={!!probe}
    level={simulation.displayedLevel??0} retry={props.onRetryStation} evidence={props.onOpenEvidence}
    swap={canSwap?swapLenses:undefined}
    location={probe?stations.find(s=>s.id===capture(inspect(probe),reach(view),stations))?.name:undefined}
    styles={{ record: armBox(L.record), support: armBox(L.support,L.bArmBottom), read:L.read }}/>
    : !modelMap && <Arms""",
).replace("wide && !modelMap && <><line", "wide && (!modelMap||probing) && <><line")
s = s.replace(
    "        {modelMap && <>{!grid.active && simLegend}",
    "        {probing && arms}\n        {modelMap && <>{!grid.active && simLegend}",
).replace("        {arms}\n        {compare}", "        {!probing && arms}\n        {compare}")
s = s.replace(
    'simulating ? "Lens B shows the same simulation at the pinned station."',
    'simulating ? "A follows the map. B stays pinned. Tap B to swap stations."',
)
f.write_text(s)
