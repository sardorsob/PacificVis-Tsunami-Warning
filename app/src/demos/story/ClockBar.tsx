import type { CSSProperties } from "react";
import { clockLabel, T_MAX, utcAt, utcDayAt } from "./clock";
import { RAMP_GRADIENT } from "./palette";

/** The clock bar's hour ticks; the reported-times lanes share them (same 0–30 h scale). */
export const HOUR_TICKS = [0, 5, 10, 15, 20, 25, 30];
type ClockBarProps = {
  t: number; playing: boolean; disabled: boolean; originUtc: string; reduced: boolean;
  onToggle: () => void; onSeek: (t: number) => void; style?: CSSProperties;
  /** The event lists published contours: the clock reads as the published clock and names its source. */
  contours?: boolean;
};
/** Play/pause and a slider whose track is the published-hour ramp. With reduced motion the button steps one hour instead. */
export function ClockBar({ t, playing, disabled, originUtc, reduced, onToggle, onSeek, style, contours = false }: ClockBarProps) {
  const clock = contours ? "the published clock" : "the clock";
  const elapsed = clockLabel(t), time = utcAt(originUtc, t), day = utcDayAt(originUtc, t);
  return <section className="story-panel story-clockbar" aria-label="Story clock" style={style}>
    <button type="button" className="story-play" onClick={onToggle} disabled={disabled || (reduced && t >= T_MAX)}
      aria-label={`${reduced ? "Step" : playing ? "Pause" : "Play"} ${clock}${reduced ? " forward one hour" : ""}`}>
      {reduced ? "+1 h" : playing ? "❚❚" : "▶"}
    </button>
    <div className="story-clockbar__track">
      <input type="range" min={0} max={T_MAX} step={0.05} value={t} disabled={disabled} style={{ ["--story-ramp" as string]: RAMP_GRADIENT }}
        aria-label="Hours after the earthquake" aria-valuetext={`${elapsed}, ${time}, ${day}`} onChange={e => onSeek(Number(e.target.value))}/>
      <div className="story-clockbar__ticks" aria-hidden="true">{HOUR_TICKS.map(h => <span key={h}>{h} h</span>)}</div>
    </div>
    <p className="story-clockbar__read"><b>{elapsed} <span>· {time}</span></b>
      <span>{day}{contours && " · NOAA/NCEI published contours"}</span></p>
  </section>;
}
