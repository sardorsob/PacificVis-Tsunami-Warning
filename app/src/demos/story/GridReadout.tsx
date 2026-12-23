import type { CellReading, PairKind } from "./gridPair";

type GridReadoutProps = { reading: CellReading | null; settled: boolean; pair: PairKind };

const depth = new Intl.NumberFormat("en-US");

function elapsed(seconds: number): string {
  if (seconds > 0 && seconds < 60) return "<1 min";
  const minutes = Math.round(seconds / 60);
  const hours = Math.floor(minutes / 60);
  return hours ? `${hours} h ${minutes % 60} min` : `${minutes} min`;
}

function gapText(reading: Extract<CellReading, { state: "valid" }>, pair: PairKind): string {
  if (reading.direction === "equal") return "Same elapsed time";
  const earlier = reading.direction === "later" ? "ETOPO 2′"
    : pair === "scale" ? "Coarsened 6′" : "GEBCO 6′";
  const minutes = Math.round(Math.abs(reading.bSeconds - reading.aSeconds) / 60);
  // The unrounded band wins when a gap rounds up into the next band.
  const edge = [5, 15, 30][reading.band];
  const gap = reading.underMinute ? "<1 min"
    : edge !== undefined && minutes >= edge ? `<${edge} min` : `about ${minutes} min`;
  return `${earlier} earlier by ${gap}`;
}

export function GridReadout({ reading, settled, pair }: GridReadoutProps) {
  const cell = settled ? reading : null;
  const gridB = pair === "scale" ? "Coarsened ETOPO2v2c 6′" : "GEBCO 2025 6′";
  return <div className="grid-readout">
    <strong>At this map cell · 20 km</strong>
    <div className="grid-readout-result" aria-live="polite" aria-atomic="true">
      {cell?.state === "withheld" && <p>No estimates: {cell.reason}.</p>}
      {cell?.state === "valid" && <>
        <p>Approx. elapsed times and depths</p>
        <dl className="grid-readout-values">
          <div><dt>ETOPO2v2c 2′</dt><dd>{elapsed(cell.aSeconds)} · {depth.format(cell.aDepthM)} m</dd></div>
          <div><dt>{gridB}</dt><dd>{elapsed(cell.bSeconds)} · {depth.format(cell.bDepthM)} m</dd></div>
        </dl>
        <p className="grid-readout-gap">{gapText(cell, pair)}</p>
      </>}
    </div>
  </div>;
}
