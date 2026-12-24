import { useId, useLayoutEffect, useMemo, useRef, useState, type PointerEvent, type RefObject } from "react";
import { ActiveRim } from "./Lens";
import { centreOn, clampK, placeName, toScreen, WorldDefs, WORLD_ID, type MapStation, type useStage, type View } from "./StoryMap";
import type { Pt } from "./layers";
import "./pair-map.css";

type PairMapProps = {
  stage: ReturnType<typeof useStage>;
  svgRef: RefObject<SVGSVGElement | null>;
  t: number;
  primary: MapStation;
  secondary: MapStation;
  zoom: number;
  onSwap: () => void;
};

const transform = ({ tx, ty, k }: View) => `translate(${tx} ${ty}) scale(${k})`;

export const compareStationPositions = (a: MapStation, b: MapStation) =>
  a.xy[0] - b.xy[0] || a.xy[1] - b.xy[1] || a.id.localeCompare(b.id);

/** True projected positions on the connector map, with two local crops at a shared scale. */
export function PairMap({ stage, svgRef, t, primary, secondary, zoom, onSwap }: PairMapProps) {
  const frame = useRef<HTMLDivElement>(null), uid = useId();
  const [size, setSize] = useState({ w: 960, h: 350 });
  useLayoutEffect(() => {
    const el = frame.current;
    if (!el) return;
    const measure = () => {
      const w = el.clientWidth, h = el.clientHeight;
      if (w && h) setSize(s => s.w === w && s.h === h ? s : { w, h });
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const { w, h } = size, compact = w < 580, thickness = compact ? 4 : 7;
  const baseRadius = Math.min(w * .15 + 2, 34 + w * .055, h * .30);
  const [west, east] = [primary, secondary].sort(compareStationPositions);
  const dx = east.xy[0] - west.xy[0], dy = east.xy[1] - west.xy[1], distance = Math.hypot(dx, dy);
  const left = w * (compact ? .225 : .212), right = w * (compact ? .775 : .766);
  const centre = (left + right) / 2;
  const zoomFactor = Number.isFinite(zoom) ? clampK(zoom, [.7, 1.6]) : 1;
  const gap = Math.max(1, right - left - 2 * (baseRadius + thickness + 12));
  // Keep the prototype's close-pair framing, but give basin-wide pairs room to show their separation.
  const spacing = (8.5 + w * .0205) * clampK(distance / 250_000, [1, 5]);
  const fit = Math.min(gap / Math.max(1, dx), h * .34 / Math.max(1, Math.abs(dy)));
  const k = zoomFactor * Math.min(spacing / Math.max(15_000, distance), fit / 1.6);
  const mid: Pt = [west.xy[0] + dx / 2, west.xy[1] + dy / 2];
  const view = centreOn({ k, tx: 0, ty: 0 }, mid, centre, h * .52);
  const magnified = { k: zoomFactor * baseRadius / clampK(distance, [15_000, 250_000]), tx: 0, ty: 0 };
  const insets = useMemo(() => [west, east].map((station, i) => {
    const active = station === primary;
    return { station, active, role: active ? "A" : "B", cx: i ? right : left, cy: h * (i ? .538 : .465),
      r: baseRadius * (active ? 1 : .78) };
  }), [west, east, primary, left, right, h, baseRadius]);
  const other = insets.find(inset => !inset.active)!;
  const combined = k * distance < 13;
  const angle = Math.atan2(dy, dx) * 180 / Math.PI;

  // Each hour label belongs to an actual contour crossing; never infer an hour between paths.
  const elapsed = Math.floor(t);
  const labels = useMemo(() => {
    const y = compact ? 47 : h * .2, my = (y - view.ty) / k, seen = new Set<number>();
    const result: { hour: number; x: number; y: number }[] = [];
    for (const { hours, parts } of stage.contours) for (const part of parts) {
      if (hours > elapsed || seen.has(hours)) continue;
      for (let i = 1; i < part.length; i++) {
        const [ax, ay] = part[i - 1], [bx, by] = part[i];
        if ((ay <= my) === (by <= my)) continue;
        const x = (ax + (bx - ax) * (my - ay) / (by - ay)) * k + view.tx;
        if (x < 24 || x > w - 24 || result.some(p => Math.abs(p.x - x) < 48)) continue;
        if (insets.some(({ cx, cy, r, active }) =>
          Math.hypot(Math.max(0, Math.abs(x - cx) - 21), Math.max(0, Math.abs(y - cy) - 10)) < r + (active ? thickness : 0) + 8)) continue;
        result.push({ hour: hours, x, y });
        seen.add(hours);
        break;
      }
    }
    return result;
  }, [compact, elapsed, h, insets, k, stage.contours, thickness, view.tx, view.ty, w]);

  // Keyboard/AT clicks work natively, but a pointer drag or cancellation must not swap.
  const press = useRef<{ id: number; x: number; y: number; cancelled: boolean } | null>(null);
  const track = (event: PointerEvent<HTMLButtonElement>) => {
    const p = press.current;
    if (p?.id === event.pointerId && Math.hypot(event.clientX - p.x, event.clientY - p.y) > 8) p.cancelled = true;
  };
  const cancel = () => { if (press.current) press.current.cancelled = true; };
  const labelWidth = 2 * Math.min(left, w - right, (right - left) / 2) - 12;

  return <div className="pair-map" ref={frame} role="group"
    aria-label={`Connected station map with zoomed insets. Station A: ${primary.name}. Station B: ${secondary.name}.`}>
    <svg ref={svgRef} className="pair-map__svg" viewBox={`0 0 ${w} ${h}`} aria-hidden="true">
      <WorldDefs coastline={stage.coastline} contours={stage.contours} paths={stage.paths} initialT={t} detail={stage.detail}/>
      <defs>
        <pattern id={`${uid}-map-grid`} x={w * .035} y={h * .54} width={Math.max(72, w * .148)} height={h * .54} patternUnits="userSpaceOnUse">
          <path className="pair-map__grid" d={`M0 ${h * .54}V0H${Math.max(72, w * .148)}`}/>
        </pattern>
        <pattern id={`${uid}-inset-grid`} width={baseRadius / 6} height={baseRadius / 6} patternUnits="userSpaceOnUse">
          <path className="pair-map__grid" d={`M0 ${baseRadius / 6}V0H${baseRadius / 6}`}/>
        </pattern>
      </defs>
      <rect width={w} height={h} fill={`url(#${uid}-map-grid)`}/>
      <g transform={transform(view)}><use href={`#${WORLD_ID}`}/></g>
      <text className="pair-map__caption" x={compact ? 16 : 26} y={compact ? 22 : 32}>Zoomed station insets</text>
      {labels.map(({ hour, x, y }) => <g key={hour} className="pair-map__hour" transform={`translate(${x} ${y})`}>
        <rect x={-21} y={-10} width={42} height={20} rx={7}/><text textAnchor="middle" y={4}>{hour} h</text>
      </g>)}
      {insets.map(({ station, role, cx, cy }) => {
        const [x, y] = toScreen(view, station.xy);
        return <line key={role} className={`pair-map__leader pair-map__role--${role}`} x1={x} y1={y} x2={cx} y2={cy}/>;
      })}
      {insets.map(({ station, active, role }, i) => {
        const [x, y] = toScreen(view, station.xy), cls = `pair-map__marker pair-map__role--${role}`;
        // Halves face outward from the two true locations when full disks would obscure each other.
        return combined
          ? <path key={role} className={cls} d={`M0 -6 A6 6 0 0 ${i} 0 6 Z`} transform={`translate(${x} ${y}) rotate(${angle})`}/>
          : <circle key={role} className={cls} cx={x} cy={y} r={active ? 5.2 : 4.6}/>;
      })}
      {insets.map(({ station, active, role, cx, cy, r }) => {
        const clip = `${uid}-${role}`;
        return <g key={station.id} className={`pair-map__role--${role}`}>
          <clipPath id={clip}><circle cx={cx} cy={cy} r={r}/></clipPath>
          {active && <ActiveRim id={uid} cx={cx} cy={cy} r={r} thickness={thickness}/>}
          <circle className="pair-map__inset-bg" cx={cx} cy={cy} r={r}/>
          <g clipPath={`url(#${clip})`}>
            <g transform={transform(centreOn(magnified, station.xy, cx, cy))}><use href={`#${WORLD_ID}`}/></g>
            <rect x={cx - r} y={cy - r} width={2 * r} height={2 * r} fill={`url(#${uid}-inset-grid)`}/>
          </g>
          <circle className="pair-map__rim" cx={cx} cy={cy} r={r} fill="none"/>
          <circle className="pair-map__rim" cx={cx} cy={cy} r={compact ? 8 : 11} fill="none"/>
          <circle className="pair-map__marker" cx={cx} cy={cy} r={compact ? 4 : 5}/>
        </g>;
      })}
    </svg>
    {insets.map(({ station, role, cx, cy, r }) => <span key={station.id} aria-hidden="true"
      className={`pair-map__inset-label pair-map__role--${role}`} title={station.name}
      style={{ left: cx, top: cy + r + (compact ? 10 : 14), width: labelWidth }}>{role} {placeName(station.name)}</span>)}
    <button type="button" className="pair-map__swap" aria-label={`Make ${secondary.name} station A`}
      style={{ left: other.cx, top: other.cy, width: 2 * other.r, height: 2 * other.r }}
      onPointerDown={e => { press.current = { id: e.pointerId, x: e.clientX, y: e.clientY, cancelled: !e.isPrimary || e.button !== 0 }; }}
      onPointerMove={track} onPointerUp={track} onPointerLeave={e => { if (e.buttons) cancel(); }} onPointerCancel={cancel}
      onClick={e => { if (e.detail === 0 || !press.current?.cancelled) onSwap(); press.current = null; }}/>
  </div>;
}
