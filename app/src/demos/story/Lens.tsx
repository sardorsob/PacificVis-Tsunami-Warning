import type { Pt } from "./layers";
import { Marker, placeName, star, WORLD_ID, type MapStation, type View } from "./StoryMap";
import type { MapCover } from "./lensMath";

type LensProps = {
  id: string; view: View; cx: number; cy: number; centre: Pt; r: number; mag: number;
  stations: MapStation[]; epicentre: Pt; variant: "a" | "b"; caption?: string;
  inset?: boolean; bearing?: number; stationId?: string; activeRim?: boolean;
  /** All events: the other epicentres, magnified as small unlabelled stars. */
  others?: Pt[];
};

function lensNames(inside: { s: MapStation; p: Pt; distance: number }[], cx: number, cy: number, r: number,
  epicentre: Pt | null, others: Pt[], stationId?: string) {
  const names = new Map<string, MapCover>();
  const priority = [...inside].sort((a, b) => Number(b.s.id === stationId) - Number(a.s.id === stationId) || a.distance - b.distance);
  for (const { s, p: [x, y], distance } of priority) {
    if (distance > r) continue;
    // Shortcut: conservative box for the existing 11 px bold labels; measure text if the font changes.
    const half = placeName(s.name).length * 3.6 + 2;
    const box = { left: x - half, right: x + half, top: y + 9, bottom: y + 24 };
    if (Math.hypot(Math.abs(x - cx) + half, Math.max(Math.abs(box.top - cy), Math.abs(box.bottom - cy))) >= r - 4) continue;
    const hits = ([px, py]: Pt, pad: number) =>
      Math.hypot(Math.max(box.left - px, px - box.right, 0), Math.max(box.top - py, py - box.bottom, 0)) <= pad;
    if (inside.some(q => q.s.id !== s.id && hits(q.p, q.s.type === "dart" ? 10 : 8)) ||
        hits([cx, cy], 8) || (epicentre && hits(epicentre, 10)) || others.some(p => hits(p, 8))) continue;
    if ([...names.values()].some(b => b.left <= box.right && b.right >= box.left && b.top <= box.bottom && b.bottom >= box.top)) continue;
    names.set(s.id, box);
  }
  return names;
}

/** A magnifier over the shared world: same map, same contours, larger. Its size carries no quantity. */
export function Lens({ id, view, cx, cy, centre, r, mag, stations, epicentre, variant, caption, inset, bearing, stationId, activeRim, others = [] }: LensProps) {
  const K = view.k * mag, at = (p: Pt): Pt => [cx + (p[0] - centre[0]) * K, cy + (p[1] - centre[1]) * K];
  const inside = stations.map(s => {
    const p = at(s.xy);
    return { s, p, distance: Math.hypot(p[0] - cx, p[1] - cy) };
  }).filter(({ distance }) => distance <= r + 10);
  const [ex, ey] = at(epicentre);
  const showEpicentre = Math.hypot(ex - cx, ey - cy) < r;
  const otherStars = others.map(at).filter(([x, y]) => Math.hypot(x - cx, y - cy) < r + 8);
  const names = variant === "a" ? lensNames(inside, cx, cy, r, showEpicentre ? [ex, ey] : null, otherStars, stationId) : undefined;
  return <g className={`story-lens story-lens--${variant}`} aria-hidden="true">
    <defs><clipPath id={id}><circle cx={cx} cy={cy} r={r}/></clipPath></defs>
    {activeRim && <ActiveRim id={id} cx={cx} cy={cy} r={r} thickness={r < 100 ? 4 : 7}/>}
    <circle className="story-lens__bg" cx={cx} cy={cy} r={r}/>
    <g clipPath={`url(#${id})`}>
      <g transform={`translate(${cx},${cy}) scale(${K}) translate(${-centre[0]},${-centre[1]})`}><use href={`#${WORLD_ID}`}/></g>
      {inside.map(({ s, p }) => <g key={s.id}>
        <Marker s={s} x={p[0]} y={p[1]} size={6} filled ring={variant === "b" && s.id === stationId ? "var(--story-b)" : undefined}/>
        {names?.has(s.id) && <text x={p[0]} y={p[1] + 20} textAnchor="middle" className="story-label story-label--strong">{placeName(s.name)}</text>}
      </g>)}
      {otherStars.map(([x, y], i) =>
        <path key={i} d={star(x, y, 6, 2.5)} className="story-epicentre story-epicentre--other"/>)}
      {showEpicentre && <path d={star(ex, ey, 9, 4)} className="story-epicentre"/>}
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
