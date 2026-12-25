import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import "./regionalWave.css";

type Meta = { id: string; width: number; height: number; bounds: [number, number, number, number]; minutes: number; sha256: string };
declare const __LOCAL_REGIONAL_WAVES__: Meta[];
const cases: Record<string, { title: string; note: string; locator: string; x: number; y: number; minute: number }> = {
  usp000juhz: { title: "Haida Gwaii", locator: "DART 46404", x: 231.22, y: 45.8525, minute: 80,
    note: "46404 marks a model cell near the recorder. NOAA used a different buoy, 46419, to fit its source." },
  usp000fshy: { title: "Tocopilla", locator: "32401 candidate", x: 285.187, y: -19.547, minute: 45,
    note: "The marker uses the NCEI report position. Published positions for DART 32401 disagree." },
  usp000jrsw: { title: "Hojancha", locator: "Offshore probe 1", x: 274, y: 9, minute: 10,
    note: "The marker is a model probe. DART 43413 was used in the source fit and lies outside this region." },
};
const views = ["ETOPO", "GEBCO", "Difference"];
const cm = (n: number) => (Math.abs(n) < 0.005 ? "0.00" : n.toFixed(2));

export function regionalMeta(id: string) {
  if (!import.meta.env.DEV || typeof __LOCAL_REGIONAL_WAVES__ === "undefined" || !Object.hasOwn(cases, id)) return;
  return __LOCAL_REGIONAL_WAVES__.find(m => m.id === id);
}

async function load(m: Meta, signal: AbortSignal) {
  const response = await fetch("/__local-regional-waves/" + m.id + ".bin", { signal, mode: "same-origin", cache: "no-store", redirect: "error" });
  const size = m.width * m.height * 9 * m.minutes / 5;
  if (response.status !== 200 || response.headers.get("content-type") !== "application/octet-stream"
      || response.headers.get("content-length") !== String(size)) throw Error("Missing wave field");
  const bytes = await response.arrayBuffer();
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  const hash = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
  if (bytes.byteLength !== size || hash !== m.sha256) throw Error("Changed wave field");
  return new DataView(bytes);
}

function read(data: DataView, cell: number) {
  const a = data.getFloat32(cell * 9, true) * 100, b = data.getFloat32(cell * 9 + 4, true) * 100;
  return { a, b, gap: b - a, flag: data.getUint8(cell * 9 + 8) };
}

function Fields({ m, data }: { m: Meta; data: DataView }) {
  const site = cases[m.id], { width, height, bounds: [west, east, south, north] } = m;
  const [time, seek] = useState(site.minute);
  const [mask, setMask] = useState(true);
  const [view, choose] = useState(0);
  const home = { x: Math.floor((site.x - west) * 15), y: height - 1 - Math.floor((site.y - south) * 15) };
  const [{ x, y }, select] = useState(home);
  const canvas = useRef<HTMLCanvasElement>(null);
  const start = (time / 5 - 1) * width * height, limit = view === 2 ? 1 : 5;
  const value = read(data, start + y * width + x);
  const lat = north - (y + .5) / 15, lon = 360 - west - (x + .5) / 15;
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
    for (let i = 0; i < width * height; i++) {
      const { a, b, gap, flag } = read(data, start + i);
      const n = [a, b, gap][view], u = Math.min(1, Math.abs(n) / limit);
      const end = n < 0 ? [67, 199, 250] : [255, 156, 64];
      const color = view === 2 && mask && flag === 2 ? [61, 67, 93] : flag === 3 ? [214, 220, 217] : !flag ? [99, 113, 123]
        : [7, 28, 49].map((c, j) => c + u * (end[j] - c));
      image.data.set([...color, 255], i * 4);
    }
    ctx.putImageData(image, 0, 0);
  }, [width, height, view, start, data, limit, mask]);
  const ratio = width / height * Math.cos((north + south) * Math.PI / 360);
  return <>
    <div className="rw-controls">
      <div role="group" aria-label="Wave field">{views.map((label, i) =>
        <button key={label} aria-pressed={view === i} onClick={() => choose(i)}>{label}</button>)}</div>
      <label><b>{time} min</b><input aria-label="Model minutes" type="range" step="5" min="5" max={m.minutes} value={time}
        onChange={e => seek(e.target.valueAsNumber)}/><span>{m.minutes} min</span></label>
    </div>
    <div className="rw-layout">
      <div className="rw-figure" style={{ maxWidth: `max(260px, calc((94dvh - 400px) * ${ratio}))` }}>
        <div className="rw-axis"><span>{360-west}°W</span><span>↑ North</span><span>{360-east}°W</span></div>
        <div className="rw-map" style={{ aspectRatio: ratio }}>
          <canvas width={width} height={height} ref={canvas} tabIndex={0} onKeyDown={key}
            aria-label="Regional wave map. Tap a cell or move the cursor with arrow keys."
            onClick={e => { const box = e.currentTarget.getBoundingClientRect();
              move(Math.floor((e.clientX - box.left) * width / box.width), Math.floor((e.clientY - box.top) * height / box.height)); }}/>
          <i style={{ left: (x + .5) * 100 / width + "%", top: (y + .5) * 100 / height + "%" }}/>
        </div>
        <p className="rw-caption">{view === 2 ? "GEBCO minus ETOPO" : views[view] + " · sea-level change"} (cm)</p>
        <div className="rw-scale"/><div className="rw-axis"><span>≤ −{limit}</span><span>0</span><span>≥ +{limit}</span></div>
        <p>Gray · withheld &nbsp; Pale · dry on both grids</p>
        {view === 2 && <label className="rw-mask"><input type="checkbox" checked={mask}
          onChange={e => setMask(e.target.checked)}/>Mask small or step-sensitive gaps in slate</label>}
      </div>
      <div className="rw-details" aria-live="polite">
        <strong>{Math.abs(lat).toFixed(3)}°{lat < 0 ? "S" : "N"} · {lon.toFixed(3)}°W</strong>
        <p>Tap the map or use arrow keys to inspect a cell.</p>
        {value.flag === 0 || value.flag === 3 ? <p>Outside shared offshore support.</p> :
          <><dl>{[value.a, value.b, value.gap].map((v, i) =>
            <div key={i}><dt>{i === 2 ? "GEBCO − ETOPO" : views[i]}</dt><dd>{cm(v)} cm</dd></div>)}</dl>
          {value.flag === 2 && <p className="rw-caution">Small or step-sensitive difference. Its direction may be unreliable.</p>}</>}
        <button onClick={() => select(home)}>Locate {site.locator}</button>
        <p>{site.note}</p>
        <p>Small or step-sensitive gaps make up over half of the paired samples. These fields are unvalidated.</p>
      </div>
    </div>
    <p className="rw-foot">Independent GeoClaw experiment · 4′ mesh with 2′ depth inputs. Only shared offshore cells at least 100 m deep at each snapshot are shown. Model time starts with assumed seafloor motion. Differences can reflect solver settings. No measured levels, historical validation or warning estimates.</p>
  </>;
}

function WaveDialog({ meta, exit }: { meta: Meta; exit: () => void }) {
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
    <header><div><small>REGIONAL MODEL</small><h2 id="rw-name">{cases[meta.id].title}</h2></div>
      <button onClick={exit}>Close</button></header>
    <p>Sea-level change · 5 min snapshots</p>
    {result === "error" ? <p role="alert">Regional comparison unavailable. Close and retry.</p>
      : result ? <Fields m={meta} data={result}/> : <p role="status">Checking wave fields…</p>}
  </dialog>, document.body);
}

export function RegionalWave({ meta, pause }: { meta: Meta; pause: () => void }) {
  const [open, show] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  return <><button ref={trigger} className="story-grid-trigger" onClick={() => { pause(); show(true); }}>Compare regional waves</button>
    {open && <WaveDialog meta={meta} exit={() => { show(false); requestAnimationFrame(() => trigger.current?.focus()); }}/>}</>;
}
