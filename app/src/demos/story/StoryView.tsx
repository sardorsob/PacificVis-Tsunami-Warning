import { useEffect, useLayoutEffect, useMemo, useRef, useState, type FocusEvent, type KeyboardEvent, type PointerEvent, type ReactNode, type RefObject } from "react";
import { layoutFor } from "../layout";
import type { AnySelection, AnyStation, DemoState, EventEntry, ViewProps } from "../types";
import { recordProviders } from "../slices";
import { arrivalDisplay, shownArrivals, type StoryArrivals } from "./arrivals";
import { Arms } from "./Arms";
import { kindLabel } from "./StationNote";
import { ClockBar } from "./ClockBar";
import { ClockColumn, ColumnHead, hourlySamples, StationReplay } from "./ClockColumn";
import { clockLabel, utcAt } from "./clock";
import { nearestHours, pointBetween, type Coastline, type Pt, type StoryLayers } from "./layers";
import { B_LENS_MAG, capture, LENS_MAG, placeBLens, type MapCover } from "./lensMath";
import { Lens } from "./Lens";
import { distinct, historyPrev, reduce, stepFocus, type NavEvent, type NavResult, type StoryNav } from "./nav";
import { offScene, ownStep, STEPS, stepBody, stepOn, validateSteps, type StepId, type StoryStep } from "./steps";
import { centreOn, clampK, fitView, originLabel, Overlay, PACIFIC_CROP, pinchView, placeName, terrainCredit, toMap, toScreen, useStage, WorldDefs, zoomAt } from "./StoryMap";
import type { KLimits, MapStation, View } from "./StoryMap";
import { Z_MAX, Z_MIN, type StoryParams } from "./url";
import { reducedMotion, useStoryClock } from "./useStoryClock";
import { StationTools } from "./StationTools";
import { EventSelect, magnitudeText, ViewSwitch } from "./ViewSwitch";
import { availableSimulation, SimulationControls, SimulationLegend, SimulationSwitch, useSimulationPlayback } from "./Simulation";
import { regionalMeta, RegionalWave } from "./RegionalWave";
import { calculatedTravel } from "./SimulationField";
import { GridCompare, GridSnapshotLegend, pauseAtGridEntry, restoreGridView, useGridComparison } from "./GridCompare";
import { GridDifferenceKey } from "./GridDifference";
import { GridReadout } from "./GridReadout";
import { componentClock, independentGridComparison } from "./gridPair";
import { samplePair } from "./gridSample";
import { escapePausesMap, waveStartDecision } from "./waveActivation";
import "./style.css";

export type StoryViewProps = ViewProps & {
  layers: StoryLayers | null; layersError: string | null; layersPending: "loading" | "retrying" | null; onRetryLayers: () => void;
  /** The index's verified 1:110m basemap: the coastline when no layers bundle has loaded. */
  basemap?: Coastline | null;
  /** The verified reported-times file, "rejected" (the event shows without its marks), undefined while it loads, or null when the event has none. */
  arrivals?: StoryArrivals | "rejected" | null;
  /** URL story fields; with state.selectedStationId (A) and state.pinnedStationId (B) they are the whole screen. */
  params: StoryParams;
  /** The single history writer (DemoApp). */
  onNav: (result: NavResult) => void;
  /** Bumped on browser Back/Forward: restore without writing history. */
  restoreKey: number;
  evidenceOpen: boolean; issues: string[]; onDismissIssues: () => void;
  /** A view-level change from the live screen (view switch); DemoApp keeps this moment in the entry being left. */
  onState: (patch: Partial<DemoState>, live: StoryNav) => void;
  /** The open event's index entry (label, origin, magnitude, listed bundles) and every listed event, for the event select. */
  entry: EventEntry; events: readonly EventEntry[];
  /** An event change from the live screen (DemoApp keeps this moment in the entry being left, then pushes the new event). */
  onEvent: (eventId: string, live: StoryNav) => void;
  /** The All events button beside the event select: DemoApp keeps this moment in the entry being left, then pushes All events for this event. */
  onAllEvents: (live: StoryNav) => void;
  /** Local preference on this browser history entry, independent of the shareable station URL. */
  simulationMode?: boolean;
  onSimulationMode?: (active: boolean) => void;
  /** Only the frame survives a view switch within this event. */
  simulationLevel?: RefObject<number | null>;
  /** Present only on direct event activation: open at zero, with or without motion. */
  startPlayback?: boolean;
  discardStart?: () => void;
  onUserPause?: (paused: boolean) => void;
  /** Test seam: the first-render viewport (the browser measures window size). */
  initialSize?: { w: number; h: number };
};
/** The lens subject: the nearest station within 400 km of the lens centre at zoom 1 (shrinking as you zoom in). It is set
 * in map units, not by the lens's on-screen footprint, so a URL names the same subject on a phone and on a desktop. */
const CAPTURE_M = 400_000, READING_RADIUS = 450_000, DRAG_SLOP = 3, SETTLE_MS = 250;
/** After React commits (a timeout, not an animation frame, so a hidden tab still gets it). */
const afterCommit = (f: () => void) => { if (typeof window !== "undefined") window.setTimeout(f, 0); };
/** Focus the element after React commits (the page views and All events, where no view-local root is at hand). */
export const focusSoon = (selector: string) => afterCommit(() => document.querySelector<HTMLElement>(selector)?.focus({ preventScroll: true }));
/** Native focus scrolling sees the scrollport, not the sticky title covering its top. */
export function keepSheetFocusVisible({ currentTarget: sheet, target }: FocusEvent<HTMLDivElement>) {
  const header = sheet.querySelector(".story-sheet__top");
  if (!header || header.contains(target)) return;
  const reveal = () => {
    const coveredBy = header.getBoundingClientRect().bottom + 4 - target.getBoundingClientRect().top;
    if (coveredBy > 0) sheet.scrollTop -= Math.ceil(coveredBy);
  };
  reveal();
  // WebKit can scroll the control underneath the sticky header after the focus event.
  requestAnimationFrame(() => { if (document.activeElement === target) reveal(); });
}
type StepAction = "back" | "next" | "returnToStep" | "explore";
/** A guided step's panel, in every view that has steps: its position ("1 of 10"), title and body, Back (inert on the first step), Next (none on the last:
 * the reader picks an event there), Return to this step where the view has it, and Skip. Hook-free; the heading takes focus as it mounts when its step
 * was entered across a remount (stepFocus). */
export function StepPanel({ step, body, onNav, canReturn = true, away = false, compact = false, children }: {
  step: StoryStep; body: string; onNav: (type: StepAction) => void; compact?: boolean;
  canReturn?: boolean;
  /** The screen has moved away from the step's scene (offScene): one plain line beside Return to this step. Nothing resets on its own. */
  away?: boolean; children?: ReactNode }) {
  const n = step.id + 1;
  const description = <><p className="story-step__body">{body}</p>{children}</>;
  return <section className="story-step" aria-label={`Story step ${n} of ${STEPS.length}`}>
    <p className="story-kicker">{n} of {STEPS.length}</p>
    <h2 className="story-step__title" id="story-step-title" tabIndex={-1}
      ref={el => { if (el && stepFocus.step === step.id) { stepFocus.step = null; el.focus({ preventScroll: true }); } }}>{step.title}</h2>
    {!compact && description}
    <div className="story-step__nav"><button type="button" aria-disabled={step.id === 0} onClick={() => onNav("back")}>Back</button>
      {step.id < STEPS.length - 1 && <button type="button" onClick={() => onNav("next")}>Next</button>}</div>
    {canReturn && away && <p className="story-small">You have moved away from this step's scene.</p>}
    <p className="story-step__links">
      {canReturn && <><button type="button" className="story-link" onClick={() => onNav("returnToStep")}>Return to this step</button>{" "}</>}
      <button type="button" className="story-link" onClick={() => onNav("explore")}>Skip to free exploration</button></p>
    {compact && description}
  </section>;
}
/** "Back to the guided story (step n)", numbered by position like the step panel; it takes focus after Skip. */
export const ResumeLink = ({ step, onResume }: { step: StepId; onResume: () => void }) => <p className="story-step__links">
  <button type="button" className="story-link story-focus-panel" onClick={onResume}>Back to the guided story (step {step + 1})</button></p>;

export function StoryView(props: StoryViewProps) {
  const { manifest, geometry, layers, state, selected, params } = props;
  // Steps belong to the open event (its records manifest names it).
  const origin = manifest.event.origin_time_utc, eventId = manifest.event.event_id, { entry } = props;
  /** Contours listed for the event; the clock waits for them only then (loading or failed: off, with Retry). */
  const listed = !!entry.layers, clockOff = listed && !layers;
  const root = useRef<HTMLElement>(null), svgRef = useRef<SVGSVGElement>(null);
  const [size, setSize] = useState(() => props.initialSize
    ?? (typeof window === "undefined" ? { w: 1440, h: 848 } : { w: window.innerWidth, h: window.innerHeight }));
  /** The top-right panel's bottom, measured after each wide render (0 until then): the right arm starts below it. */
  const [panelBottom, setPanelBottom] = useState(0);
  const { stationIds, stations, epicentre, coastline, contours, paths, anchors, detail } = useStage(manifest, geometry, layers, props.basemap, props.entry);
  const b = params.compare ? props.pinned : null;
  const bStation = b ? stations.find(s => s.id === b.station.station_id) ?? null : null;
  const simulationAvailable = params.step === "explore" && availableSimulation(eventId);
  const travel = calculatedTravel(eventId);
  const simulating = simulationAvailable && (props.simulationMode ?? true);
  const layout = layoutFor(size.w, size.h, 420, panelBottom, !!bStation), motionOK = !reducedMotion();
  // Keep more of the modeled front visible around the phone lens; the title stays at its normal height.
  const L = simulating && layout.mode === "narrow" ? { ...layout, r: Math.min(layout.r, 53) } : layout;
  const [mapCovers, setMapCovers] = useState<MapCover[]>([]);
  const between = useMemo(() => { const a = anchors.get(10); return a ? pointBetween(contours, a, 11) : null; }, [anchors, contours]);
  const reported = useMemo(() => props.arrivals && props.arrivals !== "rejected" ? arrivalDisplay(props.arrivals) : props.arrivals ?? null, [props.arrivals]);
  /** Steps belong to their event (Tōhoku 1–7, Illapel 8); an event without steps has nothing to check. */
  const stepsError = useMemo(() => {
    try { validateSteps(stationIds, eventId); return null; } catch (e) { return e instanceof Error ? e.message : "Story steps are invalid."; }
  }, [stationIds, eventId]);

  // ---- navigation: one reducer, one writer ----
  const nav: StoryNav = { ...params, a: state.selectedStationId, b: state.pinnedStationId };
  const navRef = useRef(nav); navRef.current = nav;
  /** The step shown here: this event's step on the Story view. Another view's step (7, carried in from Reported times) only offers the way back to it. */
  const stepNow = stepOn(params.step, eventId, "story");
  const simulation = useSimulationPlayback(simulating && geometry ? eventId : null, !motionOK, props.startPlayback !== undefined, props.simulationLevel);
  const scenario = independentGridComparison(eventId);
  const gridEvent = params.step === "explore" && geometry
    && (simulating ? scenario || travel : scenario && !simulationAvailable) ? eventId : null;
  const grid = useGridComparison(gridEvent, props.restoreKey, scenario);
  const gridEligible = Object.values(grid.availablePairs).some(Boolean);
  const component = gridEvent && gridEligible ? componentClock(gridEvent) : undefined;
  const modelMap = simulating || grid.active;
  const [gridSettled, setGridSettled] = useState(true);
  const fitK = fitView(PACIFIC_CROP, size.w, size.h).k;
  const stepTarget = ({ lens }: StoryStep): Pt | null => "station" in lens ? stations.find(x => x.id === lens.station)?.xy ?? null
    : lens.point === "epicentre" ? epicentre : between ?? epicentre;
  /** The step whose lens target applies: the current step, or in Explore the step it was entered from. */
  const own = (id: StepId | null) => id !== null && ownStep(id, eventId) ? id : null;
  const lensStep = (n: StoryNav) => { const id = own(typeof n.step === "number" ? n.step : n.from); return id === null ? null : STEPS[id]; };
  const targetOf = (n: StoryNav): Pt => {
    if (n.at) return [n.at[0] * 1000, n.at[1] * 1000];
    const step = lensStep(n);
    return (step ? stepTarget(step) : null) ?? stations.find(s => s.id === n.a)?.xy ?? epicentre;
  };
  const kLimits: KLimits = [fitK * Z_MIN, fitK * Z_MAX];
  const viewFor = (n: StoryNav): View => centreOn({ k: clampK(fitK * n.z, kLimits), tx: 0, ty: 0 }, targetOf(n), L.cx, L.cy);
  const [view, setView] = useState<View>(() => viewFor(nav));
  const viewRef = useRef(view); viewRef.current = view;
  const [sheetExpanded, setSheetExpanded] = useState(false);
  useEffect(() => setSheetExpanded(false), [L.mode]);
  // Use the rendered footprints: editorial copy, records and disclosures can change panel heights.
  useLayoutEffect(() => {
    if (!bStation || !root.current || !svgRef.current) return;
    const svg = svgRef.current;
    const panels = [...root.current.querySelectorAll(".story-column,.story-compare,.story-arm,.story-clockbar,.story-sim-bar,.story-sheet,.story-zoom,.story-lens-title")]
      .filter(el => !el.closest(".story-sheet") || el.classList.contains("story-sheet"));
    const measure = () => {
      const { left: x, top: y } = svg.getBoundingClientRect();
      const next = panels.flatMap(el => {
        const { left, right, top, bottom, width, height } = el.getBoundingClientRect();
        if (!width || !height) return [];
        return [{ left: left - x, right: right - x, top: top - y, bottom: bottom - y }];
      });
      setMapCovers(prev => prev.length === next.length && next.every((box, i) => {
        const p = prev[i]; return p.left === box.left && p.right === box.right && p.top === box.top && p.bottom === box.bottom;
      }) ? prev : next);
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    panels.forEach(el => observer.observe(el));
    return () => observer.disconnect();
  }, [bStation?.id, size, sheetExpanded, L.titleBottom, !!geometry, simulating, grid.active]);
  /** Polite announcements: lens settle/swap, pause and the one-hour step. A step change moves focus instead. */
  const [said, setSaid] = useState("");
  const clock = useStoryClock({ initialT: params.t, svgRef, paths, motionOK, onCommit: (kind, t) => dispatch({ type: kind, t }),
    onPause: t => { if (!modelMap) setSaid(`Clock paused at ${clockLabel(t)}.`); } });
  useEffect(() => {
    if (grid.active) return;
    const start = waveStartDecision(props.startPlayback, {
      exploring: params.step === "explore", motionOK, hidden: document.hidden, mapReady: !!geometry, mapFailed: !!props.geometryError,
      model: simulating ? simulation : undefined,
      published: listed ? props.layersError ? "error" : layers ? "ready" : "loading" : undefined,
    });
    if (start === "wait" || start === "none") return;
    if (start === "model") simulation.toggle();
    if (start === "published") clock.play(0);
    props.discardStart?.();
  }, [props.startPlayback, props.geometryError, props.layersError, motionOK, params.step, geometry, simulating, listed, simulation.status, simulation.displayedLevel, simulation.max, layers, grid.active]);
  const userPlayback = (paused: boolean) => { props.discardStart?.(); props.onUserPause?.(paused); };
  const changeSimulation = (active: boolean) => {
    if (active === simulating) return;
    if (active) { clock.stop(false); clock.cancelSeek(); setSaid(""); }
    else { simulation.stop(); if (grid.active) closeGrid(false); }
    props.onSimulationMode?.(active);
  };
  const anim = useRef(0), userMoved = useRef(false), settleTimer = useRef(0), moving = useRef(false);
  /** Cancel a pending settle; settleTimer is 0 exactly when none is pending. */
  const dropSettle = () => { window.clearTimeout(settleTimer.current); settleTimer.current = 0; };
  /** The glide in flight; `settleAs` is set when it ends in a lens settle (true = explicit push). */
  const pending = useRef<{ target: View; settleAs?: boolean } | null>(null);
  /** An explicit pick (push) cut short by a drag, pinch, wheel or key still owes its push to the next settle. */
  const owedPush = useRef(false);
  const cancelGlide = () => {
    if (pending.current?.settleAs) owedPush.current = true;
    moving.current = false; pending.current = null; if (typeof cancelAnimationFrame === "function") cancelAnimationFrame(anim.current);
  };
  const stopCamera = () => { dropSettle(); cancelGlide(); discardPointers(); owedPush.current = false; clock.cancelSeek(); };
  const showGridInspection = () => { root.current?.querySelector(".story-sheet")?.scrollTo(0, 0); };
  const openGrid = () => {
    if (!gridEligible) return;
    const step = simulating ? pauseAtGridEntry(simulation) : null;
    if (!scenario && step === null) return;
    if (simulating && step === null) simulation.stop();
    stopCamera();
    clock.stop(false);
    // A published clock may be running or still waiting to commit a scrub.
    // Save that pause, never the independent diagnostic's snapshot time.
    if (!simulating && clock.tRef.current !== params.t) dispatch({ type: "playEnd", t: clock.tRef.current });
    props.discardStart?.();
    if (scenario) setSaid("");
    setGridSettled(true);
    showGridInspection();
    grid.open(scenario ? null : step, { view: viewRef.current, cx: L.cx, cy: L.cy, fitK, userMoved: userMoved.current, station: lensStation });
  };
  const discardGrid = () => { stopCamera(); grid.close(); };
  const closeGrid = (returnFocus = true) => {
    const entry = grid.entry;
    discardGrid();
    if (entry) {
      userMoved.current = entry.userMoved;
      land(restoreGridView(entry, { cx: L.cx, cy: L.cy, fitK }));
    }
    if (returnFocus) afterCommit(() => root.current?.querySelector<HTMLButtonElement>(".story-grid-trigger")?.focus({ preventScroll: true }));
  };
  /** Land on `v` now; viewRef is updated first so a settle in the same tick reads the landed view. */
  const land = (v: View, settleAs?: boolean) => { viewRef.current = v; setView(v); if (settleAs !== undefined) settle(settleAs); };
  const glide = (target: View, settleAs?: boolean) => {
    cancelGlide();
    // A hidden tab pauses animation frames: land at once rather than leave the lens stranded mid-glide.
    if (!motionOK || typeof requestAnimationFrame !== "function" || document.visibilityState === "hidden") return land(target, settleAs);
    const from = viewRef.current, t0 = performance.now(); moving.current = true; pending.current = { target, settleAs };
    const step = (now: number) => { const p = Math.min(1, (now - t0) / 420), e = 1 - (1 - p) ** 3;
      if (p >= 1) { moving.current = false; pending.current = null; land(target, settleAs); return; }
      setView({ k: from.k + (target.k - from.k) * e, tx: from.tx + (target.tx - from.tx) * e, ty: from.ty + (target.ty - from.ty) * e });
      anim.current = requestAnimationFrame(step); };
    anim.current = requestAnimationFrame(step);
  };
  const run = (r: NavResult) => {
    for (const e of r.effects) {
      if (e.kind === "stopPlay") clock.stop(false);
      else if (e.kind === "play") { simulation.stop(); clock.play(e.from, e.until); }
      else if (e.kind === "aim") {
        dropSettle();
        discardPointers();
        userMoved.current = !!e.point;
        const v = e.point ? centreOn(viewRef.current, e.point, L.cx, L.cy) : viewFor(r.nav);
        if (e.instant) { cancelGlide(); land(v); } else glide(v);
        owedPush.current = false; // the new entry already records this camera
      }
      else if (e.kind === "focus") {
        const selector = e.target === "step" ? "#story-step-title" : ".story-focus-panel";
        afterCommit(() => root.current?.querySelector<HTMLElement>(selector)?.focus({ preventScroll: true }));
      }
      else if (e.kind === "collapseSheet") setSheetExpanded(false);
    }
    if (r.history !== "back" && !r.effects.some(e => e.kind === "play") && r.nav.t !== clock.tRef.current) clock.set(r.nav.t);
  };
  const ctx = () => ({ motionOK: motionOK && !clockOff, stationIds, prevEntryStep: historyPrev(), evidenceOpen: props.evidenceOpen, playing: clock.playing,
    sheetExpanded });
  // The URL's t is written only when play ends or pauses, so every action starts from the live clock: otherwise a no-op
  // (Escape over the evidence dialog) or Compare during play would rewind the clock to the last committed time.
  const live = (): StoryNav => ({ ...navRef.current, t: clock.tRef.current });
  const dispatch = (ev: NavEvent) => {
    const now = live(), r = reduce(now, ev, ctx());
    if (ev.type === "escape" && escapePausesMap(r)) userPlayback(true);
    else if (r.history !== "none" && ev.type !== "playEnd" && ev.type !== "seekEnd") props.discardStart?.();
    if (r.nav.a !== now.a || r.nav.b !== now.b || r.nav.compare !== now.compare) discardLensPress();
    run(r); navRef.current = r.nav; props.onNav(r);
  };

  // Browser Back/Forward: the URL is already restored by DemoApp; move lens and clock to it without writing history.
  const restoreSeen = useRef(props.restoreKey);
  const restoring = props.restoreKey !== restoreSeen.current;
  useEffect(() => {
    if (props.restoreKey === restoreSeen.current) return;
    restoreSeen.current = props.restoreKey; simulation.stop(); run(reduce(nav, { type: "popstate", nav }, ctx()));
  }, [props.restoreKey]);
  // Geometry or contours can arrive after the first render: aim once each, unless the reader has moved the map.
  const placed = useRef(stations.length > 0);
  useEffect(() => { if (!placed.current && stations.length) { placed.current = true; setView(viewFor(navRef.current)); } }, [stations.length]);
  useEffect(() => {
    const lens = lensStep(navRef.current)?.lens, aimsBetween = !!lens && "point" in lens && lens.point === "between-10-11";
    if (between && aimsBetween && !grid.active && !userMoved.current && !navRef.current.at) setView(viewFor(navRef.current));
  }, [between]);

  const centre = toMap(view, L.cx, L.cy);
  const reach = (v: View) => CAPTURE_M * Math.min(1, fitK / v.k); // zoomed out, the capture never grows past 400 km
  const lensStation = grid.entry ? grid.entry.station : stations.length ? capture(centre, reach(view), stations) : null;
  // The station under the lens drives the panels; while the map moves the URL is untouched, at rest it is corrected in place.
  // Only a lens move triggers this: after Back/Forward the URL changes first and the view follows a render later, so
  // reacting to selectedStationId would rewrite the restored entry with the old lens station.
  // A glide passing over stations is not a choice (it settles at its target), and dragging across B never re-picks B.
  useEffect(() => {
    if (restoring || grid.active || !lensStation || lensStation === state.selectedStationId || pending.current) return;
    if (moving.current) { if (lensStation !== state.pinnedStationId) props.onNav({ nav: { ...live(), a: lensStation }, history: "none", effects: [] }); }
    else props.onNav({ nav: distinct({ ...live(), a: lensStation }, stationIds), history: "replace", effects: [] });
  }, [lensStation]);
  const settle = (explicit = false) => {
    dropSettle();
    if (grid.active) { setGridSettled(true); return; }
    const v = viewRef.current, c = toMap(v, L.cx, L.cy);
    const station = stations.length ? capture(c, reach(v), stations) : null;
    setSaid(`${stations.find(s => s.id === station)?.name ?? "Open Pacific"} under the lens.`);
    const at: Pt = [Math.round(c[0] / 1000), Math.round(c[1] / 1000)], z = Math.round((v.k / fitK) * 100) / 100;
    const push = explicit || owedPush.current; owedPush.current = false;
    dispatch({ type: "lensSettle", at, z, station, explicit: push });
  };
  // Handlers bound once (wheel) and timers (settle) go through refs, so they always read the current layout and zoom.
  const settleRef = useRef(settle); settleRef.current = settle;
  const settleSoon = () => {
    if (grid.active) { showGridInspection(); setGridSettled(false); }
    dropSettle(); settleTimer.current = window.setTimeout(() => { settleTimer.current = 0; settleRef.current(); }, SETTLE_MS);
  };
  /** Leave for another view from exactly what is on screen: land a glide, settle a pending move, then hand over the live moment. */
  const handOver = () => {
    if (grid.active) { discardGrid(); return; }
    const g = pending.current; if (g) { cancelGlide(); land(g.target, g.settleAs); } if (settleTimer.current) settle();
  };
  const switchView = (view: DemoState["view"]) => { handOver(); props.onState({ view }, live()); };
  const switchEvent = (id: string) => { handOver(); props.onEvent(id, live()); };
  const events = <EventSelect events={props.events} value={props.entry.event_id} onEvent={switchEvent} onAll={() => { handOver(); props.onAllEvents(live()); }}/>;
  const focusStation = (id: string, explicit = false) => {
    if (grid.active) return;
    const s = stations.find(x => x.id === id); if (s) glide(centreOn(viewRef.current, s.xy, L.cx, L.cy), explicit);
  };
  const cycle = (d: 1 | -1) => {
    if (!stations.length) return;
    const i = Math.max(0, stations.findIndex(s => s.id === (lensStation ?? state.selectedStationId)));
    focusStation(stations[(i + d + stations.length) % stations.length].id);
  };
  const away = (p: Pt) => Math.hypot(p[0] - centre[0], p[1] - centre[1]);
  const atOrigin = !lensStation && away(epicentre) < reach(view);
  const reading = useMemo(() => atOrigin ? null : nearestHours(contours, centre[0], centre[1], READING_RADIUS),
    [atOrigin, contours, centre[0], centre[1]]);
  const nearest = useMemo(() => stations.reduce<MapStation | null>((best, s) => !best || away(s.xy) < away(best.xy) ? s : best, null),
    [stations, centre[0], centre[1]]);

  // ---- input: one finger or the mouse pans, two fingers pinch; a finger left after a pinch never re-bases the pan ----
  const fingers = useRef(new Map<number, Pt>());
  /** `g`: the glide this press interrupted; a tap without a drag lands it, so the screen matches the entry just written. */
  const drag = useRef<{ x: number; y: number; v: View; moved: boolean; g: typeof pending.current; tap: "A" | "B" | "blocked" | null } | null>(null);
  const pinch = useRef<{ from: [Pt, Pt]; v: View } | null>(null);
  const discardPointers = () => { fingers.current.clear(); drag.current = null; pinch.current = null; };
  const discardLensPress = () => { if (drag.current?.tap) discardPointers(); };
  // Includes pair changes from the live camera, which do not go through dispatch.
  useLayoutEffect(discardLensPress, [nav.a, nav.b, nav.compare, props.restoreKey]);
  const local = (e: PointerEvent<SVGSVGElement>): Pt => {
    const r = e.currentTarget.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top];
  };
  const pair = (): [Pt, Pt] => { const [a, b] = fingers.current.values(); return [a, b]; };
  const bScreen = bStation ? toScreen(view, bStation.xy) : null;
  const bPlace = bScreen ? placeBLens(bScreen, L.bSlot, [L.cx, L.cy], L.r, L.bR, size.w, size.h, mapCovers) : null;
  const bSlot = bPlace?.center ?? L.bSlot;
  const lensAt = ([x, y]: Pt) => !bStation ? null
    : Math.hypot(x - L.cx, y - L.cy) <= L.r + 1 ? "A"
    : Math.hypot(x - bSlot[0], y - bSlot[1]) <= L.bR + 1 ? "B" : null;
  const cameraBusy = () => moving.current || pending.current !== null;
  const canSwap = !!bStation && nav.b === bStation.id && nav.a !== nav.b && stations.some(s => s.id === nav.a);
  const swapLenses = () => {
    if (grid.active || !canSwap || !bStation || navRef.current.b !== bStation.id || cameraBusy()) return;
    const v = viewRef.current, center = toMap(v, L.cx, L.cy);
    // The outgoing entry already includes the live seek and camera, even if their debounces have not fired.
    clock.cancelSeek();
    dispatch({ type: "swapLenses", center, target: bStation.xy, z: v.k / fitK });
    setSaid(`${bStation.name} is now primary.`);
  };
  const startMoving = () => { const g = pending.current; cancelGlide(); if (!grid.active) clock.stop(); moving.current = true; return g; };
  const onPointerDown = (e: PointerEvent<SVGSVGElement>) => {
    const point = local(e);
    fingers.current.set(e.pointerId, point); e.currentTarget.setPointerCapture(e.pointerId);
    if (fingers.current.size === 2) {
      if (grid.active) { showGridInspection(); dropSettle(); setGridSettled(false); }
      startMoving(); drag.current = null; pinch.current = { from: pair(), v: viewRef.current };
    }
    else if (fingers.current.size === 1) {
      const tap = e.button === 0 ? lensAt(point) : null;
      // A lens press can become a normal drag or pinch, but a tap leaves the map and live clock alone.
      const g = tap ? null : startMoving();
      drag.current = { x: e.clientX, y: e.clientY, v: viewRef.current, moved: false, g, tap: tap === "B" && cameraBusy() ? "blocked" : tap };
    }
  };
  const onPointerMove = (e: PointerEvent<SVGSVGElement>) => {
    if (!fingers.current.has(e.pointerId)) return;
    fingers.current.set(e.pointerId, local(e));
    const p = pinch.current; if (p) { if (fingers.current.size >= 2) setView(pinchView(p.v, p.from, pair(), kLimits)); return; }
    const d = drag.current; if (!d) return;
    const dx = e.clientX - d.x, dy = e.clientY - d.y;
    if (!d.moved && Math.hypot(dx, dy) > DRAG_SLOP) {
      if (grid.active) { showGridInspection(); dropSettle(); setGridSettled(false); }
      if (d.tap) { startMoving(); d.v = viewRef.current; d.tap = null; }
      d.moved = true;
    }
    if (d.moved) setView({ ...d.v, tx: d.v.tx + dx, ty: d.v.ty + dy });
  };
  const onPointerUp = (e: PointerEvent<SVGSVGElement>) => {
    if (!fingers.current.delete(e.pointerId)) return;
    if (pinch.current) {
      if (fingers.current.size === 0) { pinch.current = null; moving.current = false; userMoved.current = true; settle(); }
      return;
    }
    const d = drag.current; drag.current = null;
    if (d?.tap) {
      if (d.tap === "B" && e.type === "pointerup" && lensAt(local(e)) === "B"
        && Math.hypot(e.clientX - d.x, e.clientY - d.y) <= DRAG_SLOP) swapLenses();
      return;
    }
    moving.current = false;
    if (!d?.moved) { if (d?.g) land(d.g.target, d.g.settleAs); return; }
    userMoved.current = true; if (lensStation && !grid.active) focusStation(lensStation); else settle();
  };
  /** Zoom 1 on the step's target, or in Explore on station A; Return to this step also restores the clock. */
  const resetView = () => {
    userMoved.current = true;
    const target = viewFor({ ...navRef.current, at: null, z: 1, from: null });
    if (grid.active) { land(target); settleSoon(); } else glide(target, false);
  };
  const zoom = (factor: number) => { cancelGlide(); userMoved.current = true; setView(v => zoomAt(v, L.cx, L.cy, factor, kLimits)); settleSoon(); };
  const onKeyDown = (e: KeyboardEvent<SVGSVGElement>) => {
    const pan: Record<string, [number, number]> = { ArrowLeft: [60, 0], ArrowRight: [-60, 0], ArrowUp: [0, 60], ArrowDown: [0, -60] };
    const step = pan[e.key];
    if (step) { e.preventDefault(); cancelGlide(); userMoved.current = true; setView(v => ({ ...v, tx: v.tx + step[0], ty: v.ty + step[1] })); settleSoon(); }
    else if (e.key === "[" || e.key === "]") cycle(e.key === "]" ? 1 : -1);
    else if (e.key === "+" || e.key === "=" || e.key === "-") { e.preventDefault(); zoom(e.key === "-" ? 1 / 1.25 : 1.25); }
  };
  const toggleRef = useRef(() => {}), escapeRef = useRef(() => {});
  toggleRef.current = () => {
    if (grid.active) return;
    if (simulating) {
      if (simulation.status !== "ready" || !simulation.max || (!motionOK && simulation.level === simulation.max)) return;
      userPlayback(!motionOK || simulation.playing);
      simulation.toggle();
      return;
    }
    if (clockOff) return;
    userPlayback(!motionOK || clock.playing);
    const next = clock.playOrStep(); if (next !== null) setSaid(`Clock ${clockLabel(next)}.`);
  };
  escapeRef.current = () => {
    if (grid.active && !props.evidenceOpen) { closeGrid(); return; }
    if (simulating && simulation.playing && !props.evidenceOpen) {
      userPlayback(true);
      simulation.stop();
    } else dispatch({ type: "escape" });
  };
  useEffect(() => {
    const key = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") escapeRef.current();
      else if (e.key === " " && !e.repeat && (e.target === document.body || e.target === svgRef.current)) { e.preventDefault(); toggleRef.current(); }
    };
    window.addEventListener("keydown", key); return () => window.removeEventListener("keydown", key);
  }, []);
  const wheelRef = useRef((_: WheelEvent) => {});
  wheelRef.current = e => {
    const svg = svgRef.current; if (!svg) return;
    e.preventDefault(); cancelGlide(); userMoved.current = true; const r = svg.getBoundingClientRect();
    setView(v => zoomAt(v, e.clientX - r.left, e.clientY - r.top, Math.exp(-e.deltaY * 0.0015), kLimits)); settleSoon();
  };
  useEffect(() => {
    const svg = svgRef.current; if (!svg) return;
    const wheel = (e: WheelEvent) => wheelRef.current(e);
    svg.addEventListener("wheel", wheel, { passive: false }); return () => svg.removeEventListener("wheel", wheel);
  }, [geometry]);
  // Browser Back/Forward: drop a pending settle or slider commit synchronously, before the restored state renders,
  // so neither writes the old screen over the restored entry.
  useEffect(() => {
    window.addEventListener("popstate", stopCamera); return () => window.removeEventListener("popstate", stopCamera);
  }, []);
  // Leaving the story view (view switch, Back to a Paired entry) must not let a pending settle or glide write history.
  useEffect(() => () => { dropSettle(); cancelGlide(); }, []);
  // Side-arm heights place connectors inside the aligned cards, including short no-record cards.
  const [armH, setArmH] = useState<[number, number]>([0, 0]);
  // The panel's rows (views, event select, Compare and its note) wrap with the panel's width and the event's name: measured, before paint.
  useLayoutEffect(() => {
    const p = L.mode === "wide" ? root.current?.querySelector<HTMLElement>(".story-compare") : null, bottom = p ? p.offsetTop + p.offsetHeight : 0;
    setPanelBottom(b => b === bottom ? b : bottom);
  });
  useLayoutEffect(() => {
    const el = root.current; if (!el || L.mode !== "wide") return;
    const [a = 0, b = 0] = [...el.querySelectorAll<HTMLElement>(".story-arm--side")].map(x => x.offsetHeight);
    setArmH(h => h[0] === a && h[1] === b ? h : [a, b]);
  });
  // Measure the real viewport (the first render used the window size).
  useEffect(() => {
    const el = root.current; if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([e]) => {
      const w = Math.round(e.contentRect.width), h = Math.round(e.contentRect.height);
      if (w && h) setSize(s => s.w === w && s.h === h ? s : { w, h });
    });
    ro.observe(el); return () => ro.disconnect();
  }, []);
  // Live resize: keep the map point under the lens and the zoom relative to the fitted Pacific; a glide in flight lands at its target.
  const lastLayout = useRef({ cx: L.cx, cy: L.cy, fitK });
  useEffect(() => {
    const prev = lastLayout.current; lastLayout.current = { cx: L.cx, cy: L.cy, fitK };
    if (prev.cx === L.cx && prev.cy === L.cy && prev.fitK === fitK) return;
    const g = pending.current, v = g?.target ?? viewRef.current; cancelGlide();
    land(centreOn({ ...v, k: v.k * (fitK / prev.fitK) }, toMap(v, prev.cx, prev.cy), L.cx, L.cy), g?.settleAs);
  }, [L.cx, L.cy, fitK]);

  // ---- derived display ----
  const t = clock.t, ocean = lensStation === null;
  const list: readonly AnyStation[] = manifest.stations;
  // No station at all only for an event without a records bundle: the lens is then always over open water.
  const lensMeta = list.find(s => s.station_id === lensStation) ?? selected?.station ?? null;
  const aSel: AnySelection | null = !lensMeta ? null : selected?.station.station_id === lensMeta.station_id ? selected
    : { station: lensMeta, status: "loading", records: null, error: null } as AnySelection;
  const counts = useMemo(() => !ocean && aSel?.records ? hourlySamples(aSel.records, state.windowId, origin) : null,
    [ocean, aSel?.records, state.windowId, origin]);
  const title = grid.active ? { name: "Lens A · grid inspection", sub: "Move the map to inspect a cell" } : simulating ? {
    name: atOrigin ? `${placeName(entry.label)} epicentre` : ocean ? "Open ocean" : lensMeta!.name,
    sub: atOrigin ? `${travel ? "Zoom lens" : "USGS location"} · M${magnitudeText(entry.magnitude)}` : ocean ? "Zoomed map view" : "Station location",
  } : atOrigin ? { name: `${placeName(entry.label)} epicentre`, sub: `USGS origin ${origin.slice(11, 19)} UTC · M${magnitudeText(entry.magnitude)}${listed ? " · the published clock starts here" : ""}` }
    : ocean ? { name: "Open Pacific", sub: reading ? `nearest published contours: ${reading.a} h and ${reading.b} h`
      : clockOff ? "contour layer unavailable" : listed ? "no published contour nearby" : "no published contours for this event" }
    : { name: lensMeta!.name, sub: `${kindLabel(lensMeta!)} · clock ${clockLabel(t)} · ${utcAt(origin, t)}` };
  const bNote = bPlace?.mode === "anchored" ? "Lens B is centered on the station."
    : bPlace?.mode === "linked" ? "Lens B is a zoomed inset. The dashed line points to the station on the map."
    : bPlace?.mode === "offscreen" ? "Station B is off-screen. Its zoomed inset has an arrow pointing towards it."
    : "Station B is behind part of the display. Its zoomed inset has an arrow pointing towards it.";
  const wide = L.mode === "wide", cine = !modelMap && clock.playing && motionOK && wide && !bStation;

  if (!geometry) return <main className="story story--loading" ref={root}>{props.geometryError
    ? <div role="alert"><p>{props.geometryError}</p><button type="button" onClick={props.onRetryGeometry}>Retry map</button>
      <p className="story-small">Compare opens the station records side by side.</p><ViewSwitch view={state.view} onView={switchView}/>{events}</div>
    : <p role="status">Loading the verified map…</p>}</main>;
  const alert = <><Notes {...props}/>{stepsError && <div role="alert" className="story-alert"><p>{stepsError}</p></div>}</>;
  // Reduced motion: the step's play becomes a jump to its end, so a link that opens at the start still has a way there.
  const canPlayStep = !!stepNow?.play && !clockOff && !clock.playing && t < stepNow.play[1];
  // The screen against the step's scene; a glide in flight is the step arriving, not the reader moving away.
  const stepPoint = stepNow && stepTarget(stepNow);
  const offStep = !!stepNow && !pending.current && offScene(stepNow, { subject: lensStation, nearTarget: !!stepPoint && away(stepPoint) < reach(view),
    b: state.pinnedStationId, compare: params.compare, t });
  const lead = stepNow && !stepsError ? <StepPanel step={stepNow} compact={!wide} body={stepBody(stepNow, { events: props.events, entry, arrivals: shownArrivals(props.arrivals) })}
    onNav={type => dispatch({ type })} away={offStep}>
    {stepNow.id === 8 && stationIds.includes("1617433") && stationIds.includes("1617760") &&
      <button type="button" className="story-step__play" onClick={() => {
        handOver();
        props.onState({ view: "paired", selectedStationId: "1617760", pinnedStationId: "1617433" }, live());
      }}>Compare Hilo and Kawaihae</button>}
    {canPlayStep && (motionOK
      ? <button type="button" className="story-step__play" onClick={() => clock.play(...stepNow.play!)}>▶ Play this step</button>
      : <button type="button" className="story-step__play" onClick={() => clock.seek(stepNow.play![1])}>
        Show this step at {clockLabel(stepNow.play![1]).replace(" 00 min", "")}</button>)}
  </StepPanel> : null;
  const resumeTo = typeof params.step === "number" ? own(params.step) : own(params.from);
  const tour = lead ? null : resumeTo !== null ? <ResumeLink step={resumeTo} onResume={() => dispatch({ type: "resumeStory" })}/>
    : <button type="button" onClick={() => dispatch({ type: "startTour" })}>Take the tour</button>;
  const pick = (id: string) => stations.length ? focusStation(id, id !== lensStation)
    : dispatch({ type: "lensSettle", at: null, z: navRef.current.z, station: id, explicit: true });
  const tools = stations.length > 0 && !stepNow && <StationTools overOcean={ocean} hidePin stations={manifest.stations} windows={manifest.windows} selectedStationId={state.selectedStationId}
    pinnedStationId={state.pinnedStationId} windowId={state.windowId} productKey={state.productKey} onSelect={pick}
    onPin={id => dispatch(id ? { type: "pin", id } : { type: "unpin" })} onWindow={windowId => props.onState({ windowId }, live())}
    onProduct={productKey => props.onState({ productKey }, live())}/>;
  const replay = !modelMap && !listed && reported && reported !== "rejected" ? reported : null;
  const pageTitle = replay ? "Reported times at stations" : undefined;
  const simHead = grid.active ? <div className="story-grid-heading"><h1 className="story-title">{grid.point ? "Point estimates" : component ? "Component estimates" : "Grid estimates"}</h1>
    <span>Not observations</span></div>
    : <h1 className="story-title">{travel ? "Estimated travel time" : "Modeled tsunami spread"}</h1>;
  const gridPair = grid.status === "ready" ? grid.pair : null;
  const gridReadout = gridPair && <GridReadout pair={grid.kind} settled={gridSettled}
    reading={gridSettled ? samplePair(gridPair, centre) : null}/>;
  const simLegend = !grid.active ? <SimulationLegend eventId={eventId} date={origin.slice(0, 10)}/>
    : gridPair && (grid.view === "difference" ? <GridDifferenceKey pair={gridPair}/>
      : <GridSnapshotLegend kind={grid.kind} date={origin.slice(0, 10)}/>);
  const terrain = terrainCredit(coastline, detail);
  const mapCredit = <p className="story-credits">{terrain} Equal Earth, 160° W.</p>;
  const column = modelMap ? wide && <aside className="story-column" aria-label={grid.active ? "Grid inspection" : "Map simulation"}>
    {simHead}{gridReadout}{simLegend}<RepairNote issues={props.issues} onDismissIssues={props.onDismissIssues}/>{!grid.active && tour}{mapCredit}
  </aside> : <ClockColumn t={t} entry={entry} paths={paths} stationName={ocean ? null : lensMeta!.name} counts={counts} alert={alert}
    lead={wide ? lead ?? tour : null} className={wide ? "" : "story-column--sheet"} title={pageTitle} head={wide}
    label="Map" reported={reported} keyOpen={!!stepNow || !stations.length} providers={recordProviders(manifest)} terrain={terrain}>{tools}</ClockColumn>;
  const panelWidth = wide ? { width: L.panel } : undefined;
  // In guided sheets, the view switch follows the guide rather than filling the sticky title.
  const views = <ViewSwitch view="story" onView={switchView}/>;
  const simulationSwitch = simulationAvailable && <SimulationSwitch travel={travel} active={simulating} onChange={changeSimulation}/>;
  const inlineEvents = !wide && !lead;
  const compare = (!inlineEvents || list.length > 1) && <section className="story-panel story-compare" style={panelWidth} aria-label="Views and comparison">
    {wide && <>{views}{simulationSwitch}</>}{!inlineEvents && events}
    {list.length > 1 && <><button type="button" disabled={grid.active} aria-pressed={params.compare} onClick={() => dispatch({ type: params.compare ? "compareOff" : "compareOn" })}>
      {params.compare ? "Remove lens B" : "Add lens B"}</button>
    <label className="story-compare__pick"><span className="story-tag story-tag--b">B</span><span className="story-sr">Pinned station B</span>
      <select aria-label="Pinned reference B" disabled={grid.active} value={params.compare ? state.pinnedStationId ?? "" : ""}
        onChange={e => dispatch(e.target.value ? { type: "pin", id: e.target.value, compare: true } : { type: "unpin" })}>
        <option value="">{params.compare ? "Unpin B" : "Choose B…"}</option>
        {list.filter(s => s.station_id !== state.selectedStationId)
          .map(s => <option key={s.station_id} value={s.station_id}>{s.name}</option>)}
      </select></label>
    {b && <p className="story-small">{grid.active && scenario ? "Lens B keeps its station pin and shows the same grid view."
      : simulating ? "Lens B shows the same simulation at the pinned station."
      : `${canSwap ? "Tap B or use Make primary to swap stations." : "B is pinned while A follows the lens."} Both share the UTC axis and the clock; heights stay station-local.`}</p>}</>}
  </section>;
  const regional = simulating && params.step === "explore" && simulation.status === "ready"
    && simulation.displayedLevel !== null ? regionalMeta(eventId) : undefined;
  const gridTrigger = regional ? <RegionalWave key={eventId + props.restoreKey} meta={regional} pause={() => {
    pauseAtGridEntry(simulation); stopCamera(); userPlayback(true);
  }}/> : gridEligible && (scenario || (simulation.status === "ready" && simulation.displayedLevel !== null)) &&
    <button type="button" className="story-grid-trigger" onClick={openGrid}>{grid.point ? "Compare point grids" : component ? "Compare component grids" : "Compare grids"}</button>;
  const bar = grid.active ? <GridCompare comparison={grid} scenario={scenario} component={component} onClose={() => closeGrid()} style={L.bar ?? undefined}/>
    : simulating ? <SimulationControls style={L.bar ?? undefined} level={simulation.level} max={simulation.max} playing={simulation.playing}
    travel={travel} status={simulation.status} reduced={!motionOK} onToggle={() => toggleRef.current()}
    onSeek={level => { userPlayback(true); simulation.seek(level); }} onRetry={simulation.retry}>
      {gridTrigger}
    </SimulationControls>
    : <ClockBar style={L.bar ?? undefined} t={t} playing={clock.playing} disabled={clockOff} contours={listed} originUtc={origin} reduced={!motionOK}
    onToggle={() => toggleRef.current()} onSeek={time => { userPlayback(true); clock.seek(time); }}>{gridTrigger}</ClockBar>;
  const file = shownArrivals(props.arrivals);
  const armBox = (box: typeof L.record, bottom = L.armBottom) => wide ? { ...box, maxHeight: bottom - box.top } : box;
  const leadY = (box: typeof L.record, h: number) => Math.min(Math.max(L.cy, box.top + 14), box.top + Math.max(h, 28) - 14);
  const arms = !modelMap && <Arms listed={listed} clockOff={clockOff} ocean={ocean} atOrigin={atOrigin} nearestName={nearest?.name ?? null} reading={reading} t={t} originUtc={origin}
    a={aSel} b={b} arrivals={file}
    windowId={state.windowId} productKey={state.productKey} onRetry={id => props.onRetryStation(id)} onOpenEvidence={props.onOpenEvidence}
    onSwap={canSwap ? swapLenses : undefined}
    styles={{ record: armBox(L.record), support: armBox(L.support, L.bArmBottom), read: L.read }}/>;
  return <main className={`story story--${L.mode}${grid.active ? " story--grids" : ""}${bStation ? " story--compare" : ""}${cine ? " story--cine" : ""}`} ref={root} data-replaying={replay && clock.playing ? "true" : undefined} data-ocean={ocean ? "1" : "0"}
    style={{ ["--ui" as string]: L.ui }}>
    <svg ref={svgRef} className="story-map" width={size.w} height={size.h} tabIndex={0} role="img"
      aria-label={(grid.active && scenario ? "Hypothetical point-source travel-time estimates, not observations. "
        : simulating ? travel ? "Calculated open-water travel times, not observations. " : "Map of modeled tsunami spread. " : `Pacific map${listed ? " of NOAA/NCEI published hourly travel-time contours" : ""} with ${stations.length ? `${stations.length} station` : "no station"} records. `)
        + "Drag or use arrow keys to move the map under the lens; pinch, + and − zoom."
        + (grid.active ? " Grid inspection; lens A reads the selected pair at its centre." : " [ and ] change station;" +
          (motionOK ? " Space plays or pauses" : " Space steps through") + (simulating ? " the simulation." : " the clock."))}
      aria-describedby={bPlace ? "story-b-location" : undefined}
      onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onPointerCancel={onPointerUp}
      onLostPointerCapture={onPointerUp} onKeyDown={onKeyDown}>
      <WorldDefs coastline={coastline} contours={contours} paths={paths} initialT={t} detail={detail} simulation={modelMap} image={grid.active ? grid.image : simulation.image}/>
      <g transform={`translate(${view.tx},${view.ty}) scale(${view.k})`}><use href="#story-world"/></g>
      <Overlay reportReplay={!modelMap && !listed} view={view} stations={stations} epicentre={epicentre} anchors={modelMap ? new Map() : anchors} t={t} aId={lensStation} width={size.w} height={size.h}
        lenses={[{ cx: L.cx, cy: L.cy, r: L.r }, ...(bStation ? [{ cx: bSlot[0], cy: bSlot[1], r: L.bR }] : [])]}
        avoid={[{ left: L.cx - L.titleW / 2, right: L.cx + L.titleW / 2, top: L.titleBottom - (L.mode === "narrow" ? 99 : 80) * L.ui, bottom: L.titleBottom }]}
        bId={b?.station.station_id ?? null} marks={!modelMap && reported && reported !== "rejected" ? reported.marks : undefined} origin={grid.active && scenario ? (component ? "Component epicentre" : "Catalog epicentre")
          : modelMap ? undefined : originLabel(entry.label, origin)}/>
      <g className="story-leads" aria-hidden="true">
        {wide && !modelMap && <><line x1={L.cx - L.r} y1={L.cy} x2={L.record.left + L.aw} y2={leadY(L.record, armH[0])}/>
          {!bStation && <line x1={L.cx + L.r} y1={L.cy} x2={L.support.left} y2={leadY(L.support, armH[1])}/>}
          <line x1={L.cx} y1={L.cy + L.r} x2={L.cx} y2={Number(L.read.top)}/></>}
        {bScreen && bPlace?.mode === "linked" && <path className="story-lead-b" d={`M${bSlot.join(" ")}L${bScreen.join(" ")}`}/>}
      </g>
      <Lens id="story-lens-a" view={view} cx={L.cx} cy={L.cy} centre={centre} r={L.r} mag={LENS_MAG} stations={stations} epicentre={epicentre}
        variant="a" stationId={lensStation ?? undefined} activeRim={!!bStation}/>
      {bStation && <Lens id="story-lens-b" view={view} cx={bSlot[0]} cy={bSlot[1]} centre={bStation.xy} r={L.bR} mag={B_LENS_MAG} stations={stations}
        epicentre={epicentre} variant="b" stationId={bStation.id} inset={bPlace?.mode !== "anchored"} caption={bPlace?.mode === "anchored" ? "B" : "B · Zoomed inset"}
        bearing={bScreen && (bPlace?.mode === "hidden" || bPlace?.mode === "offscreen")
          ? Math.atan2(bScreen[1] - bSlot[1], bScreen[0] - bSlot[0]) * 180 / Math.PI : undefined}/>}
    </svg>
    <div className="story-zoom" role="group" aria-label="Map zoom">
      <button type="button" aria-label="Zoom in" onClick={() => zoom(1.25)}>+</button>
      <button type="button" aria-label="Zoom out" onClick={() => zoom(1 / 1.25)}>−</button>
      <button type="button" aria-label="Reset view" onClick={resetView}>Reset</button>
    </div>
    <div className="story-lens-title" style={{ left: L.cx, top: L.titleBottom, maxWidth: L.titleW }}>
      <p className="story-lens-title__name">{title.name}</p><p className="story-lens-title__sub">{title.sub}</p></div>
    {wide ? <>{arms}{column}{compare}{bar}</>
      : <div className={`story-sheet story-sheet--${L.mode}${sheetExpanded ? " story-sheet--expanded" : ""}`} style={L.sheet ?? undefined}
        onFocusCapture={keepSheetFocusVisible}>
        <div className="story-sheet__top"><div className="story-sheet__head">{modelMap ? simHead : <ColumnHead originUtc={origin} title={pageTitle}/>}</div>
          <button type="button" className="story-sheet__handle" aria-expanded={sheetExpanded} onClick={() => setSheetExpanded(x => !x)}>
            {sheetExpanded ? "Collapse panel" : "Expand panel"}</button>{!grid.active && <>{simulationSwitch}{!lead && views}</>}</div>
        {lead}
        {lead && views}
        {inlineEvents && <>{bar}{gridReadout}{grid.active && simLegend}{events}</>}
        {grid.active && <>{views}{simulationSwitch}</>}
        {stations.length > 0 && !modelMap && <div className="story-sheet__nav"><button type="button" onClick={() => cycle(-1)}>‹ Previous station</button>
          <button type="button" onClick={() => cycle(1)}>Next station ›</button></div>}
        {lead && bar}
        {modelMap && <>{!grid.active && simLegend}<RepairNote issues={props.issues} onDismissIssues={props.onDismissIssues}/></>}
        {replay && <StationReplay display={replay} t={t}/>}
        {arms}
        {compare}{!grid.active && tour}{column}{modelMap && mapCredit}
      </div>}
    {bPlace && <p className="story-sr" id="story-b-location">{bStation?.name}. {bNote}</p>}
    <p className="story-sr" aria-live="polite">{said}</p>
  </main>;
}

type NotesProps = Pick<StoryViewProps, "layersPending" | "layersError" | "onRetryLayers" | "issues" | "onDismissIssues" | "entry">;
/** Layer loading/failure, wave availability and URL repair notes shared by the event views. */
export function Notes({ layersPending, layersError, onRetryLayers, issues, onDismissIssues, entry }: NotesProps) {
  return <>
    {!entry.layers && <p className="story-small">{availableSimulation(entry.event_id)
      ? calculatedTravel(entry.event_id) ? "Travel estimates on Map are separate from the station clock."
        : "The simulation on Map is separate from the station clock."
      : "Station reports only. No wave animation is available for this event."}</p>}
    {layersPending && <p role="status" className="story-alert">{layersPending === "retrying" ? "Retrying" : "Loading"} the published contour layer…</p>}
    {layersError && <div role="alert" className="story-alert"><p>Published contour layer unavailable: {layersError}</p>
      <button type="button" onClick={onRetryLayers}>Retry contours</button></div>}
    <RepairNote issues={issues} onDismissIssues={onDismissIssues}/>
  </>;
}
/** What a repaired link restored, dismissible (every view and All events). */
export const RepairNote = ({ issues, onDismissIssues }: Pick<NotesProps, "issues" | "onDismissIssues">) => issues.length > 0 &&
  <div role="status" className="story-alert"><p>This link was repaired:</p>
    <ul>{issues.map((issue, i) => <li key={i}>{issue}</li>)}</ul>
    <button type="button" onClick={onDismissIssues}>Dismiss</button></div>;
