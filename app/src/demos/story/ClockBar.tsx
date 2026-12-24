import type { CSSProperties, ReactNode } from "react";
import { clockLabel, T_MAX, utcAt, utcDate } from "./clock";
import { RAMP_GRADIENT } from "./palette";

/** The clock bar's hour ticks; the reported-times lanes share them (same 0–30 h scale). */
export const HOUR_TICKS = [0, 5, 10, 15, 20, 25, 30];
export function PlaybackButton({ subject, playing, atEnd, disabled, reduced, onToggle }: {
  subject: "simulation" | "the clock" | "the published clock" | "travel estimates"; playing: boolean; atEnd: boolean;
  disabled: boolean; reduced: boolean; onToggle: () => void;
}) {
  const model = subject === "simulation";
  const travel = subject === "travel estimates";
  const label = reduced ? travel ? "Advance 10 minutes" : model ? "Advance one model level" : `Step ${subject} forward one hour`
    : `${playing ? "Pause" : atEnd ? "Replay" : "Play"} ${subject}`;
  return <button type="button" className="story-play" onClick={onToggle} disabled={disabled || (reduced && atEnd)}
    aria-label={label} title={label}>
    {reduced ? travel ? "+10m" : model ? "+1" : "+1 h" : playing ? "❚❚" : atEnd ? "↻" : "▶"}
  </button>;
}
type ClockBarProps = {
  t: number; playing: boolean; disabled: boolean; originUtc: string; reduced: boolean;
  onToggle: () => void; onSeek: (t: number) => void; style?: CSSProperties;
  /** The event lists published contours: the clock reads as the published clock and names its source. */
  contours?: boolean;
  showDate?: boolean;
  children?: ReactNode;
};
/** Play/pause and a slider whose track is the published-hour ramp. With reduced motion the button steps one hour instead. */
export function ClockBar({ t, playing, disabled, originUtc, reduced, onToggle, onSeek, style, contours = false, showDate = false, children }: ClockBarProps) {
  const clock = contours ? "the published clock" : "the clock";
  const time = utcAt(originUtc, t), date = utcDate(originUtc, t);
  return <section className="story-panel story-clockbar" aria-label="Story clock" style={style}>
    <PlaybackButton subject={clock} playing={playing} atEnd={t >= T_MAX} disabled={disabled} reduced={reduced} onToggle={onToggle}/>
    <div className="story-clockbar__track">
      <input type="range" min={0} max={T_MAX} step={0.05} value={t} disabled={disabled} style={{ ["--story-ramp" as string]: RAMP_GRADIENT }}
        aria-label="Hours after the earthquake" aria-valuetext={`${clockLabel(t)}, ${time}, ${date}`} onChange={e => onSeek(Number(e.target.value))}/>
      <div className="story-clockbar__ticks" aria-hidden="true">{HOUR_TICKS.map(h => <span key={h}>{h} h</span>)}</div>
    </div>
    <p className="story-clockbar__read"><b>{clockLabel(t)}</b><span>{time}{showDate ? " · " + date : contours && " · NOAA/NCEI published contours"}</span>{children}</p>
  </section>;
}
