import { useEffect, useState, type CSSProperties, type ReactNode, type RefObject } from "react";
import { calculatedTravel, useSimulationField } from "./SimulationField";
import { PlaybackButton } from "./ClockBar";
import "./simulation.css";

declare const __LOCAL_SIMULATION_IDS__: string[];

export const availableSimulation = (id: string) => calculatedTravel(id) || (import.meta.env.DEV
  && typeof __LOCAL_SIMULATION_IDS__ !== "undefined" && __LOCAL_SIMULATION_IDS__.includes(id));

/** Keep existing station and authored clock links in their original view. */
export const stationLink = (search: string) => {
  const q = new URLSearchParams(search);
  return q.get("view") === "radial" || ["t", "selected", "pinned", "window", "product"].some(key => q.has(key)) || q.get("cmp") === "1";
};

export const simulationHistory = (eventId: string, active: boolean) => ({ localSimulation: { eventId, active } });

/** An app-authored station-shaped URL restores this entry's mode; a shared link has no entry state. */
export function simulationFromEntry(search: string, eventId: string, state: unknown) {
  const stored = (state as { localSimulation?: { eventId?: string; active?: boolean } } | null)?.localSimulation;
  return stored?.eventId === eventId && typeof stored.active === "boolean" ? stored.active : !stationLink(search);
}

/** Pace playback from the displayed raster so slow clients don't skip every in-flight draw. */
export function afterSimulationFrame(displayed: number | null, requested: number, advance: () => void) {
  if (displayed !== requested) return;
  const timer = setTimeout(advance, 100);
  return () => clearTimeout(timer);
}

export function useSimulationPlayback(eventId: string | null, reduced: boolean, fromStart = false, savedLevel?: RefObject<number | null>) {
  const [rawLevel, setRawLevel] = useState(() => savedLevel?.current ?? (fromStart ? 0 : 45));
  const [playing, setPlaying] = useState(false);
  const { image, status, max, displayedLevel, retry } = useSimulationField(eventId, rawLevel);
  const active = eventId !== null, ready = status === "ready";
  const level = ready ? Math.min(rawLevel, max) : rawLevel;
  useEffect(() => { if (savedLevel) savedLevel.current = level; }, [savedLevel, level]);
  useEffect(() => {
    if (!active || !ready || reduced || level === max) setPlaying(false);
  }, [active, ready, reduced, level === max]);
  useEffect(() => {
    if (!playing) return;
    const pauseWhenHidden = () => { if (document.hidden) setPlaying(false); };
    document.addEventListener("visibilitychange", pauseWhenHidden);
    return () => document.removeEventListener("visibilitychange", pauseWhenHidden);
  }, [playing]);
  useEffect(() => {
    if (!active || !ready || !playing || reduced || level === max) return;
    return afterSimulationFrame(displayedLevel, level, () => {
      if (document.hidden) setPlaying(false);
      else setRawLevel(level + 1);
    });
  }, [active, ready, playing, max, reduced, level, displayedLevel]);
  const seek = (value: number) => {
    setPlaying(false); setRawLevel(Math.max(0, Math.min(max, value)));
  };
  const toggle = () => {
    if (!ready) return;
    if (reduced) { seek(level + 1); return; }
    if (!playing && level === max) setRawLevel(0);
    setPlaying(!playing && !document.hidden);
  };
  return { level, playing, seek, toggle, stop: () => setPlaying(false), image, status, max, displayedLevel, retry };
}

export function SimulationSwitch({ active, onChange, travel }: { active: boolean; onChange: (active: boolean) => void; travel?: boolean }) {
  return <div className="story-sim-switch" role="group" aria-label="Map layer">
    <button type="button" aria-pressed={active} onClick={() => onChange(true)}>{travel ? "Travel times" : "Simulation"}</button>
    <button type="button" aria-pressed={!active} onClick={() => onChange(false)}>Station reports</button>
  </div>;
}

type SimulationStatus = "idle" | "loading" | "ready" | "error";
export const travelElapsed = (level: number) => `${Math.floor(level / 6)} h ${level % 6 * 10} min`;
export function SimulationControls({ level, max, playing, status, reduced, onToggle, onSeek, onRetry, style, travel, children }: {
  travel?: boolean;
  level: number; max: number; playing: boolean; status: SimulationStatus; reduced: boolean;
  onToggle: () => void; onSeek: (level: number) => void; onRetry: () => void; style?: CSSProperties;
  children?: ReactNode;
}) {
  const progress = max > 0 ? Math.round(level * 100 / max) : 0;
  const elapsed = travelElapsed(level);
  return <section className="story-panel story-clockbar story-sim-bar" aria-label={travel ? "Calculated travel times" : "Simulation playback"} style={style}>
    {status === "error"
      ? <div role="alert">Simulation unavailable. <button type="button" onClick={onRetry}>Retry simulation</button></div>
      : status !== "ready" ? <p role="status">Loading the simulation…</p>
      : <>
        <PlaybackButton subject={travel ? "travel estimates" : "simulation"} playing={playing} atEnd={level === max} disabled={max === 0} reduced={reduced} onToggle={onToggle}/>
        <div className="story-clockbar__track">
          <input type="range" min={0} max={max} step={1} value={level} aria-label={travel ? "Time since earthquake" : "Model progression"}
            aria-valuetext={travel ? elapsed : `${progress}% of model progression`} aria-describedby="story-sim-progression-definition"
            onChange={e => onSeek(e.target.valueAsNumber)} disabled={max === 0}/>
        </div>
        <div className="story-clockbar__read"><b>{travel ? elapsed : `${progress}%`}</b><span>{travel ? "Since quake" : "Model progression"}</span>{children}</div>
      </>}
    {status !== "ready" && children}
  </section>;
}

const COMPOUND = new Set(["usp0007jcu", "usp000gs2d", "usp000h2g9", "usp000h5np"]);
export function SimulationLegend({ eventId, date }: { eventId: string; date: string }) {
  if (calculatedTravel(eventId)) return <div className="story-sim-legend story-travel-key">
    <p><b>Two estimates, not observations.</b></p>
    <ul>
      <li><span className="story-sim-key story-sim-key--between"/> One grid reached</li>
      <li><span className="story-sim-key story-sim-key--latest"/> Both · last 50 min</li>
      <li><span className="story-sim-key story-sim-key--earlier"/> Both · earlier</li>
      <li><span className="story-sim-key"/> Neither yet</li>
      <li><span className="story-sim-key story-sim-key--held"/> No estimate shown</li>
    </ul>
    <p className="story-small" id="story-sim-progression-definition">Depth grids show timing, not height. Nearshore cells and gaps over 1 h are hidden.</p>
    <p className="story-small">GEBCO 2025 · ETOPO2v2c<br/>{date} event · Local experiment</p>
  </div>;
  return <div className="story-sim-legend">
    <p><b>Modeled, not observed.</b> Independent of station time.</p>
    <ul>
      <li><span className="story-sim-key story-sim-key--latest"/> Latest modeled spread</li>
      <li><span className="story-sim-key story-sim-key--earlier"/> Earlier modeled spread</li>
      <li><span className="story-sim-key"/> Not yet reached or no value</li>
    </ul>
    <p className="story-small" id="story-sim-progression-definition">Percentage of the field’s maximum model level, not ocean area or time.</p>
    <p className="story-small">IHCantabria · IH-Tsusy (Tsunami-HySEA)<br/>{date} event · Local preview</p>
    {COMPOUND.has(eventId) && <p className="story-small">Multiple sources: a single source point does not represent this sequence.</p>}
    {eventId === "usp0008rpa" && <p className="story-small">A possible delayed submarine slump is not represented by the earthquake alone.</p>}
  </div>;
}
