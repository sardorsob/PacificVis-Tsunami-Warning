import { CELL_STRIDE, type GridPair } from "./gridPair";
import "./gridDifference.css";

const BANDS = [
  { label: "0–<5", color: "#ffdd83" },
  { label: "5–<15", color: "#ef8e22" },
  { label: "15–<30", color: "#b63160" },
  { label: "30–60", color: "#3b0d3f" },
] as const;
const WITHHELD = "#777e87";
const PIXELS = new Uint32Array(Uint8Array.from([...BANDS.map(band => band.color), WITHHELD].flatMap(hex => [
  Number.parseInt(hex.slice(1, 3), 16), Number.parseInt(hex.slice(3, 5), 16), Number.parseInt(hex.slice(5, 7), 16), 255,
])).buffer);

/** Paint the already validated UL05 flags; rounded seconds cannot recover the exact bands. */
export function differencePixels({ width, height, data }: GridPair): Uint8ClampedArray<ArrayBuffer> {
  const pixels = new Uint32Array(width * height);
  for (let i = 0, offset = 12; i < pixels.length; i++, offset += CELL_STRIDE) {
    const state = data.getUint8(offset);
    // The vector basemap covers land; differences between land masks remain withheld.
    pixels[i] = state === 0 ? PIXELS[data.getUint8(offset + 1) & 3] : PIXELS[4];
  }
  return new Uint8ClampedArray(pixels.buffer);
}

export function GridDifferenceKey({ pair }: { pair: GridPair }) {
  return <section className="story-grid-difference-key" aria-label="Travel-time difference key">
    <p><strong>Absolute difference (minutes)</strong> · ETOPO2v2c 2′ and {pair.pair === "scale"
      ? "coarsened ETOPO2v2c 6′" : "GEBCO 2025 6′"}</p>
    <ul role="list">{BANDS.map(({ label, color }) => <li key={label}>
      <span aria-hidden="true" style={{ backgroundColor: color }}/>{label}
    </li>)}</ul>
    <p><span className="story-grid-difference-key__held" aria-hidden="true" style={{ backgroundColor: WITHHELD }}/>
      Gray: withheld (unsupported, beyond 30 h, or {pair.pair === "scale"
        ? "gap over 60 min in this pair or the ETOPO–GEBCO check" : "over 60 min apart"}). White: land.</p>
    <p>Full travel times, independent of playback. Two estimates, not observations.</p>
  </section>;
}
