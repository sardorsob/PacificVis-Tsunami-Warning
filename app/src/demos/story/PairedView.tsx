import { useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject } from "react";
import { NoReference, StationCard } from "../StationCard";
import { ClockBar } from "./ClockBar";
import { clockLabel } from "./clock";
import { isSlice } from "../slices";
import { compareStationPositions, PairMap } from "./PairMap";
import { reportRulers } from "./ReportRuler";
import { historyPrev, reduce, type NavEvent, type StoryNav } from "./nav";
import { StationTools } from "./StationTools";
import { fitView, originLabel, Overlay, PACIFIC_CROP, terrainCredit, toScreen, useStage, WorldDefs } from "./StoryMap";
import { kicker } from "./ClockColumn";
import { focusSoon, Notes, type StoryViewProps } from "./StoryView";
import { reducedMotion, useStoryClock } from "./useStoryClock";
import { EventSelect, ViewSwitch } from "./ViewSwitch";
import type { DemoState } from "../types";
import "./style.css";

/** Paired: two stations' full records, side by side on the shared clock, under a Pacific band that names A and B. */
export function PairedView(props: StoryViewProps) {
  const { manifest, geometry, layers, state, selected, pinned } = props;
  const origin = manifest.event.origin_time_utc;
  const stage = useStage(manifest, geometry, layers, props.basemap, props.entry);
  const { stationIds, stations, epicentre, coastline, contours, paths, anchors, detail } = stage;
  const A = state.selectedStationId, B = state.pinnedStationId;
  const primary = stations.find(s => s.id === A), secondary = stations.find(s => s.id === B);
  const [overview, setOverview] = useState(false);
  const [zoom, setZoom] = useState(100);
  const [fullRecord, setFullRecord] = useState(false);
  const pair = primary && secondary && !overview;
  const { ruler, closeUp } = useMemo(() => reportRulers(props.arrivals ?? null, A, B), [props.arrivals, A, B]);
  const canFocus = primary && secondary && closeUp && selected && pinned && [selected, pinned].every(s =>
    isSlice(s) && s.station.product !== "archive_window" && s.records &&
    Date.parse(s.records.window.start_utc) <= closeUp.start && Date.parse(s.records.window.end_utc_exclusive) > closeUp.end);
  const band = useRef<HTMLDivElement>(null), svgRef = useRef<SVGSVGElement>(null);
  // The overview stays fitted to the Pacific, independent of the local inset zoom.
  const [size, setSize] = useState({ w: 960, h: 260 });
  // Measured before the first paint (the 960 × 260 default is only for the server render), then kept in step by ResizeObserver.
  useLayoutEffect(() => {
    const el = band.current; if (!el) return;
    const fit = (w: number, h: number) => { w = Math.round(w); h = Math.round(h); if (w && h) setSize(s => s.w === w && s.h === h ? s : { w, h }); };
    fit(el.clientWidth, el.clientHeight);
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([e]) => fit(e.contentRect.width, e.contentRect.height));
    ro.observe(el); return () => ro.disconnect();
  }, []);
  const view = fitView(PACIFIC_CROP, size.w, size.h);

  const { clock, navRef, live, dispatch, toggle, said, motionOK, clockOff } = usePageClock(props, svgRef, paths, stationIds);
  const swap = () => dispatch({ type: "swapPair", target: secondary?.xy ?? null });
  const pick = (id: string) => {
    if (id === state.selectedStationId) return;
    if (id === B) return swap();
    const s = stations.find(x => x.id === id);
    dispatch({ type: "lensSettle", at: s ? [Math.round(s.xy[0] / 1000), Math.round(s.xy[1] / 1000)] : null, z: navRef.current.z, station: id, explicit: true });
  };

  const t = clock.t, cursorMs = Date.parse(origin) + t * 3_600_000;
  const card = { windowId: state.windowId, productKey: state.productKey, cursorMs, closeUp: canFocus && !fullRecord ? closeUp : undefined,
    onOpenEvidence: props.onOpenEvidence, onRetryStation: props.onRetryStation };
  const tools = <StationTools stations={manifest.stations} windows={manifest.windows} selectedStationId={A} pinnedStationId={B} windowId={state.windowId}
    productKey={state.productKey} onSelect={pick} onPin={id => { setOverview(false); dispatch(id ? { type: "pin", id } : { type: "unpin" }); }}
    onWindow={windowId => props.onState({ windowId }, live())} onProduct={productKey => props.onState({ productKey }, live())}/>;
  const bar = <ClockBar showDate t={t} playing={clock.playing} disabled={clockOff} contours={!!props.entry.layers} originUtc={origin} reduced={!motionOK}
    onToggle={toggle} onSeek={clock.seek}/>;
  return <main className="story story--paired" aria-label="Compare station records">
    <header className="paired-head">
      <div><p className="story-kicker">{kicker(origin)}</p><h1 className="story-title">Compare records</h1>
        <p className="story-small">Each station keeps its own scale and datum; heights are not compared.
          {props.entry.layers && " NOAA/NCEI contours are travel-time estimates, not station reports."}</p></div>
      <div className="paired-head__tools"><ViewSwitch view="paired" onView={v => props.onState({ view: v }, live())}/>
        <EventSelect events={props.events} value={props.entry.event_id} onEvent={id => props.onEvent(id, live())} onAll={() => props.onAllEvents(live())}/></div>
    </header>
    <Notes {...props}/>
    <section className={pair ? "paired-band paired-band--focus" : "paired-band"} aria-label="Station map" ref={band}>
      {pair ? <PairMap stage={stage} svgRef={svgRef} t={t} primary={primary} secondary={secondary} zoom={zoom / 100} onSwap={swap}/>
      : geometry ? <>
        <svg ref={svgRef} width={size.w} height={size.h} aria-hidden="true">
          <WorldDefs coastline={coastline} contours={contours} paths={paths} initialT={t} detail={detail}/>
          <g transform={`translate(${view.tx},${view.ty}) scale(${view.k})`}><use href="#story-world"/></g>
          <Overlay view={view} stations={stations} epicentre={epicentre} anchors={anchors} t={t} aId={A} bId={B} width={size.w} height={size.h} labelA
            origin={originLabel(props.entry.label, origin)}/>
        </svg>
        {stations.map(s => {
          const [x, y] = toScreen(view, s.xy), isA = s.id === A, isB = s.id === B, name = `${s.name} (${s.id})`;
          return <button key={s.id} type="button" className={`paired-station${isA ? " paired-station--a" : isB ? " paired-station--b" : ""}`}
            style={{ left: x, top: y }} aria-pressed={isA} onClick={() => pick(s.id)}
            aria-label={isA ? `Selected A: ${name}` : isB ? `Pinned reference B: ${name}. Make it A` : `Make ${name} A`}/>;
        })}
      </> : props.geometryError ? <div role="alert" className="story-alert"><p>Map unavailable: {props.geometryError}</p>
        <button type="button" onClick={props.onRetryGeometry}>Retry map</button><p className="story-small">The records below stay available.</p></div>
        : <p role="status" className="story-small">Loading the verified map…</p>}
    </section>
    <div className="paired-strip">
      {bar}
      <p className="paired-clock-date">White line: shared clock
        <strong>{pair ? "Select B to switch focus" : "Select a station to make it A"}</strong></p>
    </div>
    <div className="paired-controls">
      {canFocus && <button type="button" onClick={() => setFullRecord(!fullRecord)}>{fullRecord ? "6 h close-up" : "Full record"}</button>}
      {primary && secondary && <button type="button" onClick={() => setOverview(!overview)}>{pair ? "Pacific overview" : "Station insets"}</button>}
      {pair && <div className="paired-zoom" role="group" aria-label="Map zoom">
        <button aria-label="Zoom out" disabled={zoom <= 70} onClick={() => setZoom(z => Math.max(70, z - 15))}>−</button>
        <button aria-label="Reset map zoom" onClick={() => setZoom(100)}>{zoom}%</button>
        <button aria-label="Zoom in" disabled={zoom >= 160} onClick={() => setZoom(z => Math.min(160, z + 15))}>+</button>
      </div>}
      <details className="paired-settings"><summary>{B ? "Station & record settings" : "Station settings / Pin B"}</summary>{tools}</details>
    </div>
    <div className={pair && compareStationPositions(primary, secondary) > 0 ? "paired-cards paired-cards--east" : "paired-cards"}>
      {/* DemoApp opens Paired only for an event with records, so A exists */}
      <StationCard key={A} selection={selected!} role="selected" {...card} clocks={ruler(A)}/>
      {pinned ? <StationCard key={B} selection={pinned} role="pinned" {...card} clocks={ruler(pinned.station.station_id)}/> : <NoReference/>}
    </div>
    <footer className="paired-foot"><p>{props.entry.layers && <>Contours are NOAA/NCEI published travel-time estimates, not times reported at a station. </>}
      The white line on each record is the shared clock; no time is picked from the records.</p>
      <p>Pacific map: Equal Earth, 160° W{props.entry.layers && " · published hourly contours lit up to the clock"}. {geometry && terrainCredit(coastline, detail)}</p>
      <p>{manifest.bundle_id} · internal descriptive evidence only. No validated arrival times, no claim about when a warning was
      issued, and no continuous ocean field.</p><p>Integrity is checked against this local manifest, not a signature against replacement of the whole bundle. Source terms and
      unknown datums remain in force.</p></footer>
    <p className="story-sr" aria-live="polite">{said}</p>
  </main>;
}

/** The page views' clock (Paired, Reported times). Same contract as the story: one reducer, DemoApp's single writer, every action from
 * the live clock. Space plays or pauses, Escape pauses, and browser Back/Forward brings the clock to the restored URL without writing history. */
export function usePageClock(props: StoryViewProps, svgRef: RefObject<SVGSVGElement | null>, paths: Map<number, string>, stationIds: readonly string[]) {
  const { layers, state, params } = props, motionOK = !reducedMotion(), clockOff = !!props.entry.layers && !layers;
  const nav: StoryNav = { ...params, a: state.selectedStationId, b: state.pinnedStationId };
  const navRef = useRef(nav); navRef.current = nav;
  const [said, setSaid] = useState("");
  const clock = useStoryClock({ initialT: params.t, svgRef, paths, motionOK, onCommit: (kind, t) => dispatch({ type: kind, t }),
    onPause: t => setSaid(`Clock paused at ${clockLabel(t)}.`) });
  const live = (): StoryNav => ({ ...navRef.current, t: clock.tRef.current });
  // Reported times' step 7 also dispatches Back, Next, Return, Skip and Resume: the step's clock, and focus to its heading or to the way back.
  const dispatch = (ev: NavEvent) => {
    const r = reduce(live(), ev, { motionOK: motionOK && !clockOff, stationIds, prevEntryStep: historyPrev(), evidenceOpen: props.evidenceOpen, playing: clock.playing });
    if (r.effects.some(e => e.kind === "stopPlay")) clock.stop(false);
    if (r.history !== "back" && r.nav.t !== clock.tRef.current) clock.set(r.nav.t);
    for (const e of r.effects) if (e.kind === "focus") focusSoon(e.target === "step" ? "#story-step-title" : ".story-focus-panel");
    props.onNav(r);
  };
  const toggle = () => { if (clockOff) return; const next = clock.playOrStep(); if (next !== null) setSaid(`Clock ${clockLabel(next)}.`); };
  const keyActions = { toggle, escape: () => dispatch({ type: "escape" }) }, keys = useRef(keyActions); keys.current = keyActions;
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") keys.current.escape();
      else if (e.key === " " && !e.repeat && e.target === document.body) { e.preventDefault(); keys.current.toggle(); }
    };
    const drop = () => clock.cancelSeek();
    window.addEventListener("keydown", key); window.addEventListener("popstate", drop);
    return () => { window.removeEventListener("keydown", key); window.removeEventListener("popstate", drop); };
  }, []);
  const restoreSeen = useRef(props.restoreKey);
  useEffect(() => {
    if (props.restoreKey === restoreSeen.current) return;
    restoreSeen.current = props.restoreKey; clock.stop(false); clock.set(params.t); focusSoon("#story-step-title");   // a step heading, where one shows
  }, [props.restoreKey]);
  return { clock, navRef, live, dispatch, toggle, said, motionOK, clockOff };
}

/** Paired for an event without a records bundle: a plain note, with a way to the views that can show it. Hook-free. */
export function NoRecordsPage(props: StoryViewProps) {
  const { state, params } = props, live = (): StoryNav => ({ ...params, a: state.selectedStationId, b: state.pinnedStationId });
  const go = (view: DemoState["view"]) => props.onState({ view }, live()), name = "Compare records";
  return <main className="story story--paired" aria-label={name}>
    <header className="paired-head">
      <div><p className="story-kicker">{kicker(props.manifest.event.origin_time_utc)}</p><h1 className="story-title">{name}</h1></div>
      <div className="paired-head__tools"><EventSelect events={props.events} value={props.entry.event_id} onEvent={id => props.onEvent(id, live())}
        onAll={() => props.onAllEvents(live())}/></div>
    </header>
    <Notes {...props}/>
    <div className="story-alert"><p>No station time series are loaded for this event. Map and Reported times show this event's reported times.</p>
      <p className="story-step__links"><button type="button" onClick={() => go("story")}>Map</button>
        <button type="button" onClick={() => go("times")}>Reported times</button></p></div>
  </main>;
}
