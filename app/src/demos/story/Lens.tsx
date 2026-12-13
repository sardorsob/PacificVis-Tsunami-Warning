import type { Pt } from "./layers";
import { Marker, star, WORLD_ID, type MapStation, type View } from "./StoryMap";

type LensProps = {
  id: string; view: View; cx: number; cy: number; centre: Pt; r: number; mag: number;
  stations: MapStation[]; epicentre: Pt; variant: "a" | "b"; caption?: string;
  inset?: boolean; bearing?: number; stationId?: string; activeRim?: boolean;
  /** All events: the other epicentres, magnified as small unlabelled stars. */
  others?: Pt[];
};
/** A magnifier over the shared world: same map, same contours, larger. Its size carries no quantity. */
export function Lens({ id, view, cx, cy, centre, r, mag, stations, epicentre, variant, caption, inset, bearing, stationId, activeRim, others = [] }: LensProps) {
  const K = view.k * mag, at = (p: Pt): Pt => [cx + (p[0] - centre[0]) * K, cy + (p[1] - centre[1]) * K];
  const inside = stations.map(s => ({ s, p: at(s.xy) })).filter(({ p }) => Math.hypot(p[0] - cx, p[1] - cy) <= r + 10);
  const [ex, ey] = at(epicentre);
  return <g className={`story-lens story-lens--${variant}`} aria-hidden="true">
    <defs><clipPath id={id}><circle cx={cx} cy={cy} r={r}/></clipPath></defs>
    {activeRim && <ActiveRim id={id} cx={cx} cy={cy} r={r} thickness={r < 100 ? 4 : 7}/>}
    <circle className="story-lens__bg" cx={cx} cy={cy} r={r}/>
    <g clipPath={`url(#${id})`}>
      <g transform={`translate(${cx},${cy}) scale(${K}) translate(${-centre[0]},${-centre[1]})`}><use href={`#${WORLD_ID}`}/></g>
      {inside.map(({ s, p }) => { const half = s.name.length * 3.1 + 2, fits = variant === "a"   // the name's box (y + 9 … y + 23) inside the rim
          && Math.hypot(Math.abs(p[0] - cx) + half, Math.max(Math.abs(p[1] + 9 - cy), Math.abs(p[1] + 23 - cy))) < r - 4;
        return <g key={s.id}><Marker s={s} x={p[0]} y={p[1]} size={6} filled ring={s.id === stationId ? "var(--story-b)" : undefined}/>
          {fits && <text x={p[0]} y={p[1] + 20} textAnchor="middle" className="story-label story-label--strong">{s.name}</text>}</g>; })}
      {others.map(at).filter(([x, y]) => Math.hypot(x - cx, y - cy) < r + 8).map(([x, y], i) =>
        <path key={i} d={star(x, y, 6, 2.5)} className="story-epicentre story-epicentre--other"/>)}
      {Math.hypot(ex - cx, ey - cy) < r && <path d={star(ex, ey, 9, 4)} className="story-epicentre"/>}
      {variant === "a" && <path d={`M${cx - 7} ${cy}H${cx + 7}M${cx} ${cy - 7}V${cy + 7}`} className="story-lens__cross"/>}
    </g>
    <circle className="story-lens__ring" cx={cx} cy={cy} r={r} strokeDasharray={inset ? "5 3" : undefined}/>
    {bearing !== undefined && <path className="story-lead-b-arrow"
      transform={`translate(${cx},${cy}) rotate(${bearing}) translate(${r},0)`}
      d="M5 0L-11 -7L-8 0L-11 7Z"/>}
    {caption && <text x={inset ? cx + r : cx} y={cy + r + 16} textAnchor={inset ? "end" : "middle"}
      className="story-label story-label--strong story-b-caption">{caption}</text>}
  </g>;
}

export function ActiveRim({ id, cx, cy, r, thickness }: { id: string; cx: number; cy: number; r: number; thickness: number }) {
  return <>
    <defs><linearGradient id={id + "-rim"} x2="1" y2="1">
      <stop stopColor="#d1e5ed"/><stop offset=".48" stopColor="#7393a1"/><stop offset=".52" stopColor="#254352"/>
      <stop offset="1" stopColor="#aac5d3"/>
    </linearGradient></defs>
    <circle cx={cx} cy={cy + 3} r={r + thickness + 2} fill="#071723" stroke="#587989" strokeWidth=".75"/>
    <circle cx={cx} cy={cy} r={r + thickness / 2} fill="none" stroke={`url(#${id}-rim)`} strokeWidth={thickness}/>
  </>;
}
