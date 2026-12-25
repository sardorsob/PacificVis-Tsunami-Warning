import { LEFT, TOP, PIXEL_M, readCell, type CellReading, type GridPair } from "./gridPair";
import type { Pt } from "./layers";

export function samplePair(pair: GridPair, [x, y]: Pt): CellReading {
  const col = Math.floor((x - LEFT) / PIXEL_M);
  // StoryMap.toMap uses SVG y-down, as does the north-first raster.
  const row = Math.floor((y - TOP) / PIXEL_M);
  return readCell(pair, col >= 0 && col < pair.width && row >= 0 && row < pair.height
    ? row * pair.width + col : -1);
}
