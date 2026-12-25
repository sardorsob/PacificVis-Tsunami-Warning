import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { bytes, events } from "../publicData";
import "./regionalWave.css";

const width = 600, height = 420, cells = width * height;
const views = ["ETOPO", "GEBCO", "Difference"];
type Meta = (typeof events)[number] & { west: number; north: number };

export function regionalMeta(id: string) {
  return events.find((m): m is Meta => m.id === id && m.family === "depth"
    && typeof m.west === "number" && typeof m.north === "number");
}

async function load(m: Meta, signal: AbortSignal) {
  const buffer = await bytes(m.id + ".depth.bin", signal);
  if (buffer.byteLength !== cells * 5) throw Error("Invalid regional depth grid");
  return new DataView(buffer);
}

// Status bytes precede two north-up planes of unsigned little-endian metres.
function read(data: DataView, cell: number) {
  const flag = data.getUint8(cell);
  if (flag !== 0) return { flag, masked: true } as const;
  const a = data.getUint16(cells + cell * 2, true);
  const b = data.getUint16(cells * 3 + cell * 2, true);
  return { masked: false, a, b, gap: b - a } as const;
}

function Fields({ m, data }: { m: Meta; data: DataView }) {
  const { west, north } = m, east = west + width / 30, south = north - height / 30;
  const [view, choose] = useState(0);
  const home = { x: Math.floor((m.lon - west) * 30), y: Math.floor((north - m.lat) * 30) };
  const [{ x, y }, select] = useState(home);
  const canvas = useRef<HTMLCanvasElement>(null);
  const limit = view === 2 ? 500 : 7000;
  const value = read(data, y * width + x);
  const lat = north - (y + .5) / 30, lon = west + (x + .5) / 30;
  function move(column: number, row: number) {
    select({ x: Math.max(0, Math.min(width - 1, column)), y: Math.max(0, Math.min(height - 1, row)) });
  }
  function key(e: KeyboardEvent<HTMLCanvasElement>) {
    const dx = Number(e.key === "ArrowRight") - Number(e.key === "ArrowLeft");
    const dy = Number(e.key === "ArrowDown") - Number(e.key === "ArrowUp");
    if (dx || dy) { e.preventDefault(); move(x + dx, y + dy); }
  }
  useEffect(() => {
    const ctx = canvas.current!.getContext("2d")!;
    const image = ctx.createImageData(width, height);
    const middle = [7, 28, 49], shallow = [132, 237, 203], deep = [17, 43, 98];
    for (let i = 0; i < cells; i++) {
      const cell = read(data, i);
      let color;
      if (cell.masked) {
        color = cell.flag === 1 ? [214, 220, 217] : [99, 113, 123];
      } else {
        const n = view === 2 ? cell.gap : view === 1 ? cell.b : cell.a;
        const u = Math.min(1, Math.abs(n) / limit);
        const start = view === 2 ? middle : shallow;
        const end = view !== 2 ? deep : n < 0 ? [67, 199, 250] : [255, 156, 64];
        color = start.map((c, j) => c + u * (end[j] - c));
      }
      image.data.set([...color, 255], i * 4);
    }
    ctx.putImageData(image, 0, 0);
  }, [view, data, limit]);
  const ratio = width / height * Math.cos((north + south) * Math.PI / 360);
  return <>
    <div className="rw-controls">
      <div role="group" aria-label="Regional depth layer">{views.map((label, i) =>
        <button key={label} aria-pressed={view === i} onClick={() => choose(i)}>{label}</button>)}</div>
    </div>
    <div className="rw-layout">
      <div className="rw-figure" style={{ maxWidth: `max(260px, calc((94dvh - 400px) * ${ratio}))` }}>
        <div className="rw-axis"><span>{-west}°W</span><span>↑ North</span><span>{-east}°W</span></div>
        <div className="rw-map" style={{ aspectRatio: ratio }}>
          <canvas width={width} height={height} ref={canvas} tabIndex={0} onKeyDown={key}
            aria-label="Regional depth map. Tap a cell or move the cursor with arrow keys."
            onClick={e => { const box = e.currentTarget.getBoundingClientRect();
              move(Math.floor((e.clientX - box.left) * width / box.width), Math.floor((e.clientY - box.top) * height / box.height)); }}/>
          <i style={{ left: (x + .5) * 100 / width + "%", top: (y + .5) * 100 / height + "%" }}/>
        </div>
        <p className="rw-caption">{view === 2 ? "GEBCO minus ETOPO" : views[view] + " depth"} (m)</p>
        <div className="rw-scale" style={view === 2 ? undefined : { background: "linear-gradient(90deg,#84edcb,#112b62)" }}/>
        <div className="rw-axis">{view === 2
          ? <><span>≤ −500</span><span>0</span><span>≥ +500</span></>
          : <><span>0</span><span>≥ 7,000</span></>}</div>
        <p>Gray · withheld &nbsp; Pale · dry on both grids</p>
      </div>
      <div className="rw-details" aria-live="polite">
        <strong>{Math.abs(lat).toFixed(3)}°{lat < 0 ? "S" : "N"} · {Math.abs(lon).toFixed(3)}°W</strong>
        <p>Tap the map or use arrow keys to inspect a cell.</p>
        {value.masked ? <p>{value.flag === 1 ? "Dry on both grids." : "Depth withheld outside shared water cells."}</p> :
          <dl>{[value.a, value.b, value.gap].map((v, i) =>
            <div key={i}><dt>{i === 2 ? "GEBCO − ETOPO" : views[i]}</dt><dd>{i === 2 && v > 0 ? "+" : ""}{v} m</dd></div>)}</dl>}
        <button onClick={() => select(home)}>Locate epicenter</button>
        <p>Depth increases downward. A positive difference means GEBCO shows deeper water.</p>
        <p>Both grids must show water. Some water bodies may be disconnected from the ocean.</p>
      </div>
    </div>
    <p className="rw-foot">NOAA ETOPO2v2c (2006) and GEBCO 2025 filtered to 2′ via GMT. The grids may use different vertical reference levels. For research only. No navigation or safety use.</p>
  </>;
}

function DepthDialog({ meta, exit }: { meta: Meta; exit: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [result, set] = useState<DataView | "error" | null>(null);
  useEffect(() => {
    const dialog = ref.current!, controller = new AbortController();
    dialog.showModal();
    load(meta, controller.signal).then(data => { if (!controller.signal.aborted) set(data); },
      () => { if (!controller.signal.aborted) set("error"); });
    return () => { controller.abort(); dialog.close(); };
  }, [meta]);
  return createPortal(<dialog className="rw" ref={ref} aria-labelledby="rw-name"
    onKeyDown={e => { e.stopPropagation(); if (e.key === "Escape") { e.preventDefault(); exit(); } }}
    onCancel={e => { e.preventDefault(); exit(); }}>
    <header><div><small>REGIONAL DEPTH</small><h2 id="rw-name">{meta.label}</h2></div>
      <button onClick={exit}>Close</button></header>
    <p>Depth only · 2′ grid · No wave heights or arrival times</p>
    {result === "error" ? <p role="alert">Regional comparison unavailable. Close and retry.</p>
      : result ? <Fields m={meta} data={result}/> : <p role="status">Checking regional depths…</p>}
  </dialog>, document.body);
}

export function RegionalWave({ meta, pause }: { meta: Meta; pause: () => void }) {
  const [open, show] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  return <><button ref={trigger} className="story-grid-trigger" onClick={() => { pause(); show(true); }}>Compare regional depths</button>
    {open && <DepthDialog meta={meta} exit={() => { show(false); requestAnimationFrame(() => trigger.current?.focus()); }}/>}</>;
}
