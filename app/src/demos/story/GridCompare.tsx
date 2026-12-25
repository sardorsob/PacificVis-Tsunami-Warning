import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { availableGridPair, fineExtension, pointScope, gapCheck, GRID_LABELS, CELL_STRIDE, loadPair, type GridPair, type PairKind } from "./gridPair";
import { differencePixels } from "./GridDifference";
import { travelElapsed, type useSimulationPlayback } from "./Simulation";
import { centreOn, toMap, type View } from "./StoryMap";
import "./gridCompare.css";

const LAST_STEP = 180;
const INDEPENDENT_STEP = 6; // 1 h on the diagnostic's own 10-minute scale.
const LEGACY_PAIRS = ["scale", "product", "source", "bathymetry"] as const;
const COAST_PAIRS = ["coastal", "fine"] as const;
const SCENARIO_PAIRS = ["product", "scale", "source", "bathymetry"] as const;
type SnapshotView = "reference" | "alternate";
type GridView = SnapshotView | "difference";
type PairRequest = { eventId: string; kind: PairKind };
type GridLayout = { cx: number; cy: number; fitK: number };
type GridEntry = GridLayout & { view: View; userMoved: boolean; station: string | null };
type Session = { request: PairRequest; restoreKey: number; view: GridView; step: number; entry: GridEntry };
type Loaded = { request: PairRequest; data: GridPair | null };

export function currentGridSession(eventId: string | null, restoreKey: number, saved: Session | null, loaded: Loaded | null) {
  const session = saved?.request.eventId === eventId && saved.restoreKey === restoreKey ? saved : null;
  const current = loaded?.request === session?.request ? loaded : null;
  return { session, current };
}

/** The entry camera belongs to the lens point, not to the inspection viewport. */
export function restoreGridView(entry: GridEntry, { cx, cy, fitK }: GridLayout) {
  if (entry.cx === cx && entry.cy === cy && entry.fitK === fitK) return entry.view;
  return centreOn({ ...entry.view, k: entry.view.k * (fitK / entry.fitK) }, toMap(entry.view, entry.cx, entry.cy), cx, cy);
}

export function pauseAtGridEntry(playback: Pick<ReturnType<typeof useSimulationPlayback>, "status" | "displayedLevel" | "seek">) {
  const step = playback.displayedLevel;
  if (playback.status !== "ready" || step === null) return null;
  playback.seek(step);
  return step;
}

const [earlier, latest, withheld] = new Uint32Array(Uint8Array.of(
  36, 151, 227, 255, 182, 244, 255, 255, 161, 167, 174, 255,
).buffer);

/** The pair has passed loadPair validation. A masked cell is never a reached cell. */
export function snapshotPixels(pair: GridPair, view: SnapshotView, step: number) {
  const rgba = new Uint8ClampedArray(pair.width * pair.height * 4);
  const pixels = new Uint32Array(rgba.buffer);
  const { data } = pair, offset = view === "reference" ? 0 : 4;
  const elapsed = step * 600, front = (step - 5) * 600;
  for (let i = 0, cell = 0; i < pixels.length; i++, cell += CELL_STRIDE) {
    if (data.getUint8(cell + 12)) pixels[i] = withheld;
    else {
      const seconds = data.getUint32(cell + offset, true);
      if (seconds <= elapsed) pixels[i] = seconds <= front ? earlier : latest;
    }
  }
  return rgba;
}

function gridHref(pair: GridPair, view: GridView, step: number | null) {
  try {
    const canvas = document.createElement("canvas");
    canvas.width = pair.width;
    canvas.height = pair.height;
    const ctx = canvas.getContext("2d");
    if (!ctx) return null;
    const pixels = view === "difference" ? differencePixels(pair) : snapshotPixels(pair, view, step ?? 0);
    ctx.putImageData(new ImageData(pixels, pair.width, pair.height), 0, 0);
    const href = canvas.toDataURL("image/png");
    return href === "data:," ? null : href;
  } catch {
    return null;
  }
}

export function useGridComparison(eventId: string | null, restoreKey: number, scenario = false) {
  const [saved, setSession] = useState<Session | null>(null);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const availablePairs = {
    scale: eventId !== null && availableGridPair(eventId, "scale"),
    product: eventId !== null && availableGridPair(eventId, "product"),
    source: eventId !== null && availableGridPair(eventId, "source"),
    bathymetry: eventId !== null && availableGridPair(eventId, "bathymetry"),
    coastal: eventId !== null && availableGridPair(eventId, "coastal"),
    point: eventId !== null && availableGridPair(eventId, "point"),
    fine: eventId !== null && availableGridPair(eventId, "fine"),
  };
  const { session, current } = currentGridSession(eventId, restoreKey, saved, loaded);
  const request = session?.request;
  useEffect(() => {
    if (saved && !session) setSession(null);
  }, [saved, session]);
  useEffect(() => {
    setLoaded(null);
    if (!request) return;
    const controller = new AbortController();
    const finish = (data: GridPair | null) => {
      if (!controller.signal.aborted) setLoaded({ request, data });
    };
    void loadPair(request.eventId, request.kind, controller.signal).then(finish, () => finish(null));
    return () => controller.abort();
  }, [request]);

  const pair = current?.data ?? null;
  const kind = request?.kind ?? "scale", view = session?.view ?? "reference", step = session?.step ?? 0;
  const snapshotStep = view === "difference" ? null : step;
  const href = useMemo(() => pair && gridHref(pair, view, snapshotStep), [pair, view, snapshotStep]);
  const image = useMemo(() => href ? <image href={href} transform="scale(20000)" x={-860} y={-425} width={1720} height={850}
    aria-hidden="true" pointerEvents="none" style={{ imageRendering: "pixelated" }}/> : null, [href]);
  return {
    active: !!session, entry: session?.entry ?? null, pair, kind, view, step, image, availablePairs,
    point: eventId ? pointScope(eventId) : undefined,
    extendedFine: eventId !== null && fineExtension(eventId),
    status: current ? href ? "ready" as const : "error" as const : "loading" as const,
    open: (step: number | null, entry: GridEntry) => {
      const kind = availablePairs.point ? "point" : (scenario ? SCENARIO_PAIRS : LEGACY_PAIRS).find(kind => availablePairs[kind])
        ?? COAST_PAIRS.find(kind => availablePairs[kind]);
      const snapshot = scenario ? INDEPENDENT_STEP : step;
      if (eventId && kind && snapshot !== null) setSession({
        request: { eventId, kind }, restoreKey, view: scenario ? "difference" : "reference", step: snapshot, entry,
      });
    },
    close: () => setSession(null),
    selectPair: (kind: PairKind) => setSession(s => s && s.request.eventId === eventId && availablePairs[kind]
      && s.request.kind !== kind ? { ...s, request: { ...s.request, kind } } : s),
    selectGrid: (view: GridView) => setSession(s => s && { ...s, view }),
    seek: (step: number) => setSession(s => s && { ...s, step: Math.min(LAST_STEP, Math.max(0, step)) }),
    retry: () => setSession(s => s && { ...s, request: { ...s.request } }),
  };
}

type GridCompareProps = { comparison: ReturnType<typeof useGridComparison>; onClose: () => void; style?: CSSProperties; scenario?: boolean; component?: string };

export function GridCompare({ comparison: c, onClose, style, scenario = false, component }: GridCompareProps) {
  const selectedControl = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => { selectedControl.current?.focus({ preventScroll: true }); }, []);
  const elapsed = travelElapsed(c.step);
  const coast = !c.extendedFine && COAST_PAIRS.some(kind => c.availablePairs[kind]);
  const pairButton = (kind: PairKind) => <button type="button" key={kind} aria-pressed={c.kind === kind}
    disabled={!c.availablePairs[kind]} ref={kind === c.kind ? selectedControl : undefined}
    onClick={() => c.selectPair(kind)}>{GRID_LABELS[kind].label}</button>;
  return <section className="story-panel story-clockbar story-grid-compare" aria-label="Compare grid estimates" style={style}>
    {c.point && <p className="story-grid-compare__scope" role="note"><strong>USGS origin</strong> · {c.point}</p>}
    {component && <p className="story-grid-compare__scope" role="note">
      <strong>USGS origin · {component}</strong> · Single component only. Other shocks are excluded. Playback keeps its own clock.
    </p>}
    <div className="story-grid-compare__choices">
      {c.point ? pairButton("point") : <div className="story-grid-compare__group" role="group" aria-label={component ? "Component alternatives" : "Grid pair"}>
        {(scenario ? SCENARIO_PAIRS : LEGACY_PAIRS.filter(kind => kind === "scale" || kind === "product" || c.availablePairs[kind]))
          .map(pairButton)}
      </div>}
      {c.extendedFine && <div className="story-grid-compare__group story-grid-compare__coast" role="group" aria-label="Fine-grid alternative">
        <strong>Alternative</strong>
        {pairButton("fine")}
      </div>}
      {coast && <div className="story-grid-compare__group story-grid-compare__coast" role="group" aria-label="Coastal alternatives">
        <strong>Coastal alternatives</strong>
        {COAST_PAIRS.map(pairButton)}
      </div>}
      <div className="story-grid-compare__group story-grid-compare__grids" role="group" aria-label="Grid view">
        <button type="button" aria-pressed={c.view === "reference"} onClick={() => c.selectGrid("reference")}>{GRID_LABELS[c.kind].a.button}</button>
        <button type="button" aria-pressed={c.view === "alternate"} onClick={() => c.selectGrid("alternate")}>{GRID_LABELS[c.kind].b.button}</button>
        <button type="button" aria-pressed={c.view === "difference"} onClick={() => c.selectGrid("difference")}>Difference</button>
      </div>
      <button type="button" className="story-grid-compare__exit" onClick={onClose}>Exit grids</button>
    </div>
    {(scenario || c.kind !== "product") && <p className="story-grid-compare__scope" aria-live="polite">
      {(scenario || c.kind === "source") && <>Hypothetical point-source estimates, not publisher maps or observations.</>}
      {c.kind === "coastal" && <> At 4′, ETOPO averages fully wet 2×2 blocks by area. The starting cell’s center can shift and narrow routes can close.</>}
      {(c.kind === "fine" || c.kind === "point") && <> Same 2′ starting cell, filtered GEBCO. Depths, masks and routes can differ. Gaps don’t measure accuracy.</>}
      {coast && (c.kind === "coastal" || c.kind === "fine") && <> The mixed 6′ ETOPO block stays excluded.</>}
      {coast && c.kind !== "coastal" && c.kind !== "fine" && <> The mixed 6′ ETOPO block rules out both coarsened 6′ comparisons.</>}
      {c.kind === "bathymetry" && <> Same 6′ starting cell and time zero. ETOPO uses area-weighted averages of fully wet 3×3 blocks. GEBCO is filtered. Depths, masks and routes can differ. Gaps don’t measure accuracy.</>}
      {c.kind === "scale" && <> Larger cells average depths and can shift the starting cell’s center or close narrow water routes.</>}
      {c.kind === "source" && <> One ETOPO cell north of the catalog cell (~3.7 km between cell centers), same elapsed zero. Not a corrected epicentre or a rupture model.</>}
    </p>}
    {c.status === "error" ? <p role="alert">Grid comparison unavailable. <button type="button" onClick={c.retry}>Retry</button></p>
      : c.status === "loading" ? <p role="status">Loading grid comparison…</p>
      : c.view !== "difference" && <div className="story-grid-compare__time">
        <p><b>{elapsed}</b> <span>{scenario ? "· independent snapshot" : "since quake"}</span></p>
        <button type="button" aria-label="Back 10 minutes" disabled={c.step === 0} onClick={() => c.seek(c.step - 1)}>−10m</button>
        <input type="range" min={0} max={LAST_STEP} step={1} value={c.step} aria-label={scenario ? "Independent snapshot elapsed time" : "Snapshot time since earthquake"}
          aria-valuetext={elapsed} onChange={e => c.seek(e.target.valueAsNumber)}/>
        <button type="button" aria-label="Forward 10 minutes" disabled={c.step === LAST_STEP} onClick={() => c.seek(c.step + 1)}>+10m</button>
      </div>}
  </section>;
}

export function GridSnapshotLegend({ kind, date }: { kind: PairKind; date: string }) {
  return <div className="story-sim-legend story-travel-key" aria-label="Grid snapshot key">
    <ul>
      <li><span className="story-sim-key story-sim-key--latest"/> Reached · last 50 min</li>
      <li><span className="story-sim-key story-sim-key--earlier"/> Reached · earlier</li>
      <li><span className="story-sim-key"/> Not yet reached</li>
      <li><span className="story-sim-key story-sim-key--held"/> No estimate shown</li>
    </ul>
    <p><b>Two estimates, not observations.</b></p>
    <p className="story-small">Timing, not height. Nearshore, unsupported or beyond 30 h, and {kind === "product"
      ? "gaps over 1 h" : `gaps over 60 min in ${gapCheck(kind)}`} are hidden.</p>
    <p className="story-small">{kind === "source" ? "ETOPO2v2c 2′ · Reference vs north start"
      : kind === "scale" ? "ETOPO2v2c · Native 2′ vs coarsened 6′" : `${GRID_LABELS[kind].a.name} vs ${GRID_LABELS[kind].b.name}`}<br/>{date} event · Local experiment</p>
  </div>;
}
