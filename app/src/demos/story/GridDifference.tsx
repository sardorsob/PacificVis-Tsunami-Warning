import { CELL_STRIDE, gapCheck, GRID_LABELS, type GridPair } from "./gridPair";
import "./gridDifference.css";

const BANDS = [
  { label: "0–<5", color: "#ffdd83" },
  { label: "5–<15", color: "#ef8e22" },
  { label: "15–<30", color: "#b63160" },
  { label: "30–60", color: "#3b0d3f" },
] as const;
const SOURCE_DIRECTIONS = [
  { label: "Same elapsed time", color: "#444259" },
  { label: "North start earlier", color: "#21b2d2" },
  { label: "North start later", color: "#f4a146" },
] as const;
const WITHHELD = "#777e87";
const colors = (hexes: readonly string[]) => new Uint32Array(Uint8Array.from(hexes.flatMap(hex => [
  Number.parseInt(hex.slice(1, 3), 16), Number.parseInt(hex.slice(3, 5), 16), Number.parseInt(hex.slice(5, 7), 16), 255,
])).buffer);
const BAND_PIXELS = colors(BANDS.map(band => band.color));
const DIRECTION_PIXELS = colors(SOURCE_DIRECTIONS.map(direction => direction.color));
const [WITHHELD_PIXEL] = colors([WITHHELD]);

/** Paint the native flags: rounded seconds cannot recover the exact band or direction. */
export function differencePixels({ width, height, data, pair }: GridPair): Uint8ClampedArray<ArrayBuffer> {
  const pixels = new Uint32Array(width * height);
  const source = pair === "source";
  for (let i = 0, offset = 12; i < pixels.length; i++, offset += CELL_STRIDE) {
    const state = data.getUint8(offset);
    // The vector basemap covers land; differences between land masks remain withheld.
    if (state !== 0) pixels[i] = WITHHELD_PIXEL;
    else {
      const flags = data.getUint8(offset + 1);
      pixels[i] = source ? DIRECTION_PIXELS[(flags >> 2) & 3] : BAND_PIXELS[flags & 3];
    }
  }
  return new Uint8ClampedArray(pixels.buffer);
}

export function GridDifferenceKey({ pair }: { pair: GridPair }) {
  const source = pair.pair === "source";
  const { a, b } = GRID_LABELS[pair.pair];
  return <section className="story-grid-difference-key" aria-label="Travel-time difference key">
    <p><strong>{source ? "Direction of change" : "Absolute difference (minutes)"}</strong> · {source ? "ETOPO2v2c 2′, reference vs north start"
      : `${a.name} and ${pair.pair === "scale" ? "coarsened ETOPO2v2c 6′" : b.name}`}</p>
    <ul role="list">{(source ? SOURCE_DIRECTIONS : BANDS).map(({ label, color }) => <li key={label}>
      <span aria-hidden="true" style={{ backgroundColor: color }}/>{label}
    </li>)}</ul>
    <p><span className="story-grid-difference-key__held" aria-hidden="true" style={{ backgroundColor: WITHHELD }}/>
      Gray: withheld (unsupported, beyond 30 h, or {pair.pair === "product"
        ? "over 60 min apart" : `gap over 60 min in ${gapCheck(pair.pair)}`}). White: land.</p>
    <p>{source ? "Color shows direction, not gap size. Check the lens for minutes." : "Full travel times, independent of playback. Two estimates, not observations."}</p>
  </section>;
}
