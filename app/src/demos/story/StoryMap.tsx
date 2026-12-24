import { memo, useEffect, useMemo, useState, type ReactNode } from "react";
import { isSliceStation } from "../slices";
import type { AnyStation, EventEntry, StageGeometry, ViewManifest } from "../types";
import { markReached, stationReplay, type ArrivalMark, type MarkKind } from "./arrivals";
import { hourPaths, labelAnchors, linePath, toSvg, type StoryLayers, type Coastline, type ContourFeature, type Pt } from "./layers";
import { contourColour } from "./palette";
import { contourStyle } from "./reveal";
import land110 from "./land-110m.svgpath?raw";
import relief from "./relief.webp";
import "./marine.css";

/** Screen transform of the stage: screen = map·k + (tx, ty). Map units are SVG-space metres. */
export type View = { k: number; tx: number; ty: number };
export const toScreen = (v: View, p: Pt): Pt => [p[0] * v.k + v.tx, p[1] * v.k + v.ty];
export const toMap = (v: View, x: number, y: number): Pt => [(x - v.tx) / v.k, (y - v.ty) / v.k];
/** The fitted Pacific every view frames (SVG-space metres: x0, y0, x1, y1). */
export const PACIFIC_CROP: [number, number, number, number] = [-6.4e6, -6.3e6, 8.9e6, 4.6e6];
/** Scale limits [min, max], set by the caller from the fitted scale so every screen shares one zoom range. */
export type KLimits = [number, number];
export const clampK = (k: number, [lo, hi]: KLimits) => Math.max(lo, Math.min(hi, k));
export function fitView(crop: [number, number, number, number], width: number, height: number, inset = { l: 0, r: 0, t: 0, b: 0 }): View {
  const w = crop[2] - crop[0], h = crop[3] - crop[1], aw = Math.max(1, width - inset.l - inset.r), ah = Math.max(1, height - inset.t - inset.b);
  const k = Math.min(aw / w, ah / h);
  return { k, tx: inset.l + (aw - w * k) / 2 - crop[0] * k, ty: inset.t + (ah - h * k) / 2 - crop[1] * k };
}
export const centreOn = (v: View, p: Pt, sx: number, sy: number): View => ({ k: v.k, tx: sx - p[0] * v.k, ty: sy - p[1] * v.k });
export function zoomAt(v: View, x: number, y: number, factor: number, limits: KLimits): View {
  const m = toMap(v, x, y), k = clampK(v.k * factor, limits);
  return { k, tx: x - m[0] * k, ty: y - m[1] * k };
}
/** Two-finger gesture from its start: zoom by the finger spread, and keep the map point under the fingers' midpoint. */
export function pinchView(v: View, from: [Pt, Pt], to: [Pt, Pt], limits: KLimits): View {
  const mid = (p: [Pt, Pt]): Pt => [(p[0][0] + p[1][0]) / 2, (p[0][1] + p[1][1]) / 2];
  const spread = (p: [Pt, Pt]) => Math.max(1, Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]));
  const m0 = mid(from), m1 = mid(to), k = clampK(v.k * spread(to) / spread(from), limits);
  return centreOn({ ...v, k }, toMap(v, m0[0], m0[1]), m1[0], m1[1]);
}

export const WORLD_ID = "story-world";
export type LandDetail = { land: string; borders: string; relief: string };
let landDetail: LandDetail | undefined;
let landRequest: Promise<LandDetail> | undefined;

export function loadLandDetail(): Promise<LandDetail> {
  return landRequest ??= (async () => {
    const shade = new Image();
    shade.src = relief;
    const [land, borders] = await Promise.all([
      import("./land-50m.svgpath?raw"), import("./borders-50m.svgpath?raw"), shade.decode(),
    ]);
    return landDetail = { land: land.default, borders: borders.default, relief };
  })().catch(error => {
    landRequest = undefined;
    throw error;
  });
}

export function useLandDetail(): LandDetail | undefined {
  const [detail, setDetail] = useState(() => landDetail);
  useEffect(() => {
    if (detail) return;
    let live = true;
    // Keep the base coastline on failure; a new mount may try again.
    void loadLandDetail().then(loaded => { if (live) setDetail(loaded); }, () => {});
    return () => { live = false; };
  }, [detail]);
  return detail;
}

export function terrainCredit(coastline: Coastline, detail?: LandDetail): string {
  if (detail) return "Natural Earth 1:50m · selected modern borders · NOAA ETOPO2v2c relief (2006).";
  if (coastline.landScale === "50m" && !coastline.fineLand && coastline.closed.includes(false))
    return "Natural Earth 1:110m land · 1:50m coastline.";
  if (coastline.landScale) return `Natural Earth 1:${coastline.landScale}.`;
  return coastline.parts.length ? "Records-bundle coastline." : "";
}

/** `paths` is hourPaths(contours), computed once by the caller. */
type WorldProps = { coastline: Coastline; contours: ContourFeature[]; paths: Map<number, string>; initialT: number; simulation?: boolean; image?: ReactNode; detail?: LandDetail };
/** The map drawn once in <defs>; the stage and every lens <use> it. Contour styling is updated imperatively by paintContours. */
export const WorldDefs = memo(function WorldDefs({ coastline, contours, paths, initialT, simulation, image, detail }: WorldProps) {
  const index = useMemo(() => new Set(contours.filter(f => f.index).map(f => f.hours)), [contours]);
  // A coastline is not a polygon: never join the ends of an open mainland path.
  const land = useMemo(() => {
    if (coastline.closed.includes(false) && coastline.landScale)
      return coastline.fineLand ?? land110;
    return linePath(coastline.parts.filter((_, i) => coastline.closed[i]), true);
  }, [coastline]);
  const coast = useMemo(() => linePath(coastline.parts), [coastline]);
  return <defs>
    <filter id="story-land-shadow" x="-5%" y="-5%" width="110%" height="120%">
      <feDropShadow dx="0" dy="21000" stdDeviation="24000" floodColor="#00152e" floodOpacity="0.55"/>
    </filter>
    <linearGradient id="story-porcelain" x1="0" y1="0" x2=".3" y2="1">
      <stop stopColor="#fffefa"/><stop offset=".65" stopColor="#f3f7f9"/><stop offset="1" stopColor="#e1edf3"/>
    </linearGradient>
    {/* Use 10 km units inside the clip. Chromium truncates metre-sized masks and images in the lens. */}
    {detail && <clipPath id="events-land-clip"><use href="#events-land" transform="scale(.0001)" clipRule="evenodd"/></clipPath>}
    <g id={WORLD_ID}>
      {simulation ? image : <>{[...paths].map(([h, d]) => { const s = contourStyle(h, initialT, index.has(h));
        return <path key={h} id={`story-hour-${h}`} className="story-contour" data-h={h} data-index={index.has(h) ? "1" : "0"}
          d={d} fill="none" stroke={s.colour} strokeDasharray={s.late ? "5 3" : undefined}
          strokeOpacity={s.opacity} strokeWidth={s.width} vectorEffect="non-scaling-stroke"/>; })}
      <path className="story-halo" data-hour={Math.floor(initialT)} d={paths.get(Math.floor(initialT)) ?? ""}
        strokeDasharray={Math.floor(initialT) > 24 ? "5 3" : undefined} stroke="#60ceff" strokeOpacity=".24" strokeWidth="10" fill="none" vectorEffect="non-scaling-stroke"/></>}
      {detail ? <>
        <path id="events-land" className="story-land" data-land="50m" d={detail.land} fillRule="evenodd" clipRule="evenodd"/>
        <g transform="scale(10000)" clipPath="url(#events-land-clip)" pointerEvents="none">
          <image href={detail.relief} x={-1730} y={-850} width={3460} height={1700} preserveAspectRatio="none"/>
          <path d={detail.borders} transform="scale(.0001)" fill="none" stroke="#536e83" strokeWidth=".75" strokeOpacity=".62" vectorEffect="non-scaling-stroke"/>
        </g>
      </> : <>
        <path className="story-land" d={land} data-land={land === land110 ? "110m" : coastline.landScale} fillRule="evenodd" filter="url(#story-land-shadow)"/>
        <path className="story-coast" d={coast} vectorEffect="non-scaling-stroke"/>
      </>}
    </g>
  </defs>;
}, (a, b) => a.coastline === b.coastline && a.contours === b.contours && a.paths === b.paths && a.simulation === b.simulation && a.image === b.image && a.detail === b.detail);

/** A soft stroke follows the exact published line. Only change geometry at a clock boundary. */
export function paintContours(root: ParentNode, t: number): void {
  const hour = Math.floor(t), halo = root.querySelector<SVGPathElement>(".story-halo");
  const changed = halo?.dataset.hour !== String(hour);
  if (changed && halo) {
    halo.dataset.hour = String(hour);
    if (hour > 24) halo.setAttribute("stroke-dasharray", "5 3"); else halo.removeAttribute("stroke-dasharray");
    halo.setAttribute("d", root.querySelector(`#story-hour-${hour}`)?.getAttribute("d") ?? "");
  }
  root.querySelectorAll<SVGPathElement>(changed ? ".story-contour" : `#story-hour-${hour}`).forEach(p => {
    const s = contourStyle(Number(p.dataset.h), t, p.dataset.index === "1");
    p.setAttribute("stroke", s.colour);
    p.setAttribute("stroke-opacity", String(s.opacity));
    p.setAttribute("stroke-width", String(s.width));
  });
}

/** "record": a records-schema-2 station, which has no station type. */
export type MapStation = { id: string; name: string; type: "coastal" | "dart" | "record"; xy: Pt };
/** The shared stage every view draws: stations and epicentre in SVG space, coastline (the layers bundle's 1:50m one when it has loaded,
 * else the index's 1:110m basemap, else the records bundle's own), published contours with their hour paths and label anchors. */
export function useStage(manifest: ViewManifest, geometry: StageGeometry | null, layers: StoryLayers | null, basemap: Coastline | null = null,
  entry?: Pick<EventEntry, "x" | "y">) {
  const detail = useLandDetail();
  const list: readonly AnyStation[] = manifest.stations;
  const stationIds = useMemo(() => list.map(s => s.station_id), [manifest]);
  const stations = useMemo<MapStation[]>(() => geometry ? list.map(s => {
    const p = geometry.points.find(q => q.id === s.station_id)!;
    return { id: s.station_id, name: s.name, type: isSliceStation(s) ? "record" : s.station_type, xy: toSvg([p.x, p.y]) };
  }) : [], [geometry, manifest]);
  // Until the map loads, the index's projected epicentre (index schema 2): the first view aims there, even for an event with no stations to re-aim to.
  const epicentre = useMemo<Pt>(() => {
    const p = geometry?.points.find(q => q.id === manifest.event.event_id) ?? (entry?.x !== undefined && entry.y !== undefined ? entry : null);
    return p ? toSvg([p.x!, p.y!]) : [0, 0];
  }, [geometry, manifest, entry?.x, entry?.y]);
  const coastline = useMemo<Coastline>(() => {
    if (layers) return layers.coastline;
    if (basemap) return basemap;
    const parts = geometry ? geometry.coastline.map(part => part.map(toSvg)) : [];
    return { parts, closed: parts.map(q => q.length > 3 && q[0][0] === q.at(-1)![0] && q[0][1] === q.at(-1)![1]) };
  }, [layers, basemap, geometry]);
  const contours = useMemo(() => layers?.contours ?? [], [layers]);
  const paths = useMemo(() => hourPaths(contours), [contours]);
  const anchors = useMemo(() => labelAnchors(contours, epicentre, 400_000, true), [contours, epicentre]);
  return { stationIds, stations, epicentre, coastline, contours, paths, anchors, detail };
}
export function star(cx: number, cy: number, outer: number, inner: number): string {
  let d = "";
  for (let i = 0; i < 10; i++) {
    const a = -Math.PI / 2 + i * Math.PI / 5, q = i % 2 ? inner : outer;
    d += `${i ? "L" : "M"}${(cx + q * Math.cos(a)).toFixed(1)} ${(cy + q * Math.sin(a)).toFixed(1)}`;
  }
  return `${d}Z`;
}
export function Marker({ s, x, y, size, filled, ring }: { s: MapStation; x: number; y: number; size: number; filled: boolean; ring?: string }) {
  const cls = `story-marker story-marker--${s.type}${filled ? " story-marker--filled" : ""}`;
  return <g aria-hidden="true">
    {ring && <circle cx={x} cy={y} r={size + 5} fill="none" stroke={ring} strokeWidth="2"/>}
    {s.type === "dart"
      ? <rect className={cls} x={x - size} y={y - size} width={2 * size} height={2 * size} transform={`rotate(45 ${x} ${y})`}/>
      : <circle className={cls} cx={x} cy={y} r={size}/>}
  </g>;
}
/** A reported-times mark: an open ring (NTWC published estimate) or a dot, square or triangle (reported time). Until the clock
 * reaches its minutes it is a faint outline; then it lights, a dot filled with its reported hour on the contour ramp. */
export function ReportMark({ kind, minutes, x, y, on }: { kind: MarkKind; minutes: number; x: number; y: number; on: boolean }) {
  const cls = `story-report story-report--${kind}${on ? " story-report--on" : ""}`, fill = on && kind !== "estimate" ? contourColour(minutes / 60) : "none";
  return kind === "estimate" || kind === "ntwc" ? <circle className={cls} cx={x} cy={y} r={kind === "estimate" ? 6 : 3} fill={fill}/>
    : kind === "tide" ? <rect className={cls} x={x - 3} y={y - 3} width={6} height={6} fill={fill}/>
    : <path className={cls} d={`M${x} ${y - 4}L${x + 4} ${y + 3}L${x - 4} ${y + 3}Z`} fill={fill}/>;
}
type Circle = { cx: number; cy: number; r: number };
type Rect = { left: number; top: number; right: number; bottom: number };
/**
 * Where a map label goes: beside its point, flipped to the left near the right edge, kept on screen, and not drawn at
 * all for a point off screen, under a lens (the lens shows that spot magnified and its title names it) or under an
 * `avoid` box such as the lens title. `middle` centres it on the point.
 */
export function placeLabel(x: number, y: number, text: string, width: number, lenses: Circle[], align: "side" | "middle" = "side",
  avoid: Rect[] = [], height = Infinity, strong = false) {
  // ponytail: width from character count (11 px labels, bold ones wider); measure with getComputedTextLength if labels change font.
  const w = text.length * (strong ? 7.2 : 6.2) + 4, h = 12, gap = 10;
  if (x < -gap || x > width + gap || y < -gap || y > height + gap) return null;  // off screen: its marker is gone, so is its label
  y = Math.min(Math.max(y, h + 2), height - 4); // a point on the top or bottom edge keeps its label on screen
  let anchor: "start" | "end" | "middle" = align === "middle" ? "middle" : "start", lx = align === "middle" ? x : x + gap;
  if (anchor === "start" && lx + w > width - 4) { anchor = "end"; lx = x - gap; }
  if (anchor === "start") lx = Math.max(4, lx);
  if (anchor === "end") lx = Math.max(4 + w, lx);
  if (anchor === "middle") lx = Math.max(4 + w / 2, Math.min(width - 4 - w / 2, lx));
  const left = anchor === "start" ? lx : anchor === "end" ? lx - w : lx - w / 2, top = y - h + 2;
  const under = lenses.some(c => {
    const nx = Math.max(left, Math.min(c.cx, left + w)), ny = Math.max(top, Math.min(c.cy, top + h));
    return (nx - c.cx) ** 2 + (ny - c.cy) ** 2 < c.r ** 2;
  });
  const covered = avoid.some(a => left < a.right && left + w > a.left && top < a.bottom && top + h > a.top);
  return under || covered ? null : { x: lx, y, anchor };
}
type OverlayProps = {
  view: View; stations: MapStation[]; epicentre: Pt; anchors: Map<number, Pt>; t: number; aId: string | null; bId: string | null;
  /** Lenses and boxes drawn over the map (screen px) and the screen size, so labels avoid them and stay on screen. */
  lenses?: Circle[]; avoid?: Rect[]; width: number; height?: number; labelA?: boolean;
  /** Reported-times marks (arrivalDisplay), over the station markers; reports sharing a place sit side by side, 12 px apart. */
  marks?: ArrivalMark[];
  reportReplay?: boolean;
  /** The epicentre's label, e.g. "Illapel origin · 22:54 UTC" (originLabel). */
  origin?: string;
};
/** An event's place: its label's text before the first comma ("Illapel, Chile" → "Illapel"). */
export const placeName = (label: string) => label.split(",")[0];
/** "{place} origin · HH:MM UTC", at the USGS origin time. */
export const originLabel = (label: string, originUtc: string) => `${placeName(label)} origin · ${originUtc.slice(11, 16)} UTC`;
/** Screen-space marks: constant size at any zoom. */
export function Overlay(props: OverlayProps) {
  const { view, stations, epicentre, anchors, t, aId, bId, lenses = [], avoid = [], width, height, labelA = false, marks = [], origin } = props;
  const replay = props.reportReplay && stationReplay(marks, t);
  const latest = replay ? [...replay.ntwc.latest, ...replay.ncei.latest] : [];
  const [ex, ey] = toScreen(view, epicentre);
  const label = (x: number, y: number, text: string, strong: boolean, align: "side" | "middle" = "side") => {
    const p = placeLabel(x, y, text, width, lenses, align, avoid, height, strong);
    return p && <text x={p.x} y={p.y} textAnchor={p.anchor} className={`story-label${strong ? " story-label--strong" : ""}`}>{text}</text>;
  };
  return <g className="story-overlay">
    <path d={star(ex, ey, 7, 3)} className="story-epicentre"/>
    {origin && label(ex, ey - 8, origin, true)}
    {[...anchors].filter(([h]) => h <= t && (h === Math.floor(t) || (h % 3 === 0 && t - h >= 2))).map(([h, p]) => {
      const [x, y] = toScreen(view, p); return <g key={h}>{label(x, y, `${h} h`, h === Math.floor(t), "middle")}</g>; })}
    {stations.map(s => { const [x, y] = toScreen(view, s.xy), isA = s.id === aId, isB = s.id === bId;
      return <g key={s.id}><Marker s={s} x={x} y={y} size={isA || isB ? 5 : 4} filled={isA || isB} ring={isB ? "var(--story-b)" : undefined}/>
        {(isB || (labelA && isA)) && label(x, y + 4, `${isB ? "B" : "A"} · ${s.name}`, true)}</g>; })}
    {marks.length > 0 && <g className="story-reports" aria-hidden="true">{marks.map(m => { const [x, y] = toScreen(view, m.xy);
      return <ReportMark key={m.key} kind={m.kind} minutes={m.minutes} x={x + (m.slot - (m.of - 1) / 2) * 12} y={y} on={markReached(m, t)}/>; })}</g>}
    {latest.map(m => {
      const [x, y] = toScreen(view, m.xy);
      return <path key={m.key} className="story-latest" aria-hidden="true" fill="none" stroke="#ffce74" strokeWidth="2.5"
        transform={`translate(${x + (m.slot - (m.of - 1) / 2) * 12} ${y})`}
        d="M-4 -9H-9V-4M4 -9H9V-4M9 4V9H4M-9 4V9H-4"/>;
    })}
  </g>;
}
