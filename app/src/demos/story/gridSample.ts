import { readCell, type CellReading, type GridPair } from "./gridPair";
import type { Pt } from "./layers";

export function samplePair(pair: GridPair, [x, y]: Pt): CellReading {
  const col = Math.floor((x + 17_200_000) / 20_000);
  // StoryMap.toMap uses SVG y-down, as does the north-first raster.
  const row = Math.floor((y + 8_500_000) / 20_000);
  return readCell(pair, col >= 0 && col < pair.width && row >= 0 && row < pair.height
    ? row * pair.width + col : -1);
}
