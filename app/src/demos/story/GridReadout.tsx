import { GRID_LABELS, type CellReading, type PairKind } from "./gridPair";

type GridReadoutProps = { reading: CellReading | null; settled: boolean; pair: PairKind };

const depth = new Intl.NumberFormat("en-US");
const roundedMinutes = (seconds: number) => Math.round(seconds / 60);

function elapsed(seconds: number): string {
  if (seconds > 0 && seconds < 60) return "<1 min";
  const minutes = roundedMinutes(seconds);
  const hours = Math.floor(minutes / 60);
  return hours ? `${hours} h ${minutes % 60} min` : `${minutes} min`;
}

function gapReadout(reading: Extract<CellReading, { state: "valid" }>, pair: PairKind) {
  if (reading.direction === "equal") return <p className="grid-readout-gap">Same elapsed time</p>;
  const earlier = reading.direction === "later" ? GRID_LABELS[pair].a.button
    : pair === "scale" ? "Coarsened 6′" : GRID_LABELS[pair].b.button;
  const minutes = roundedMinutes(Math.abs(reading.bSeconds - reading.aSeconds));
  const displayedGap = Math.abs(roundedMinutes(reading.bSeconds) - roundedMinutes(reading.aSeconds));
  // The unrounded band wins when a gap rounds up into the next band.
  const edge = [5, 15, 30][reading.band];
  const bounded = edge !== undefined && minutes >= edge;
  const gap = reading.underMinute ? "<1 min" : bounded ? `<${edge} min` : `about ${minutes} min`;
  const change = pair === "source" ? `North start ${reading.direction}` : `${earlier} earlier`;
  return <>
    <p className="grid-readout-gap">{`${change} by ${gap}`}</p>
    {(reading.underMinute || displayedGap !== minutes || (bounded && displayedGap >= edge)) &&
      <p>Times and gap rounded separately.</p>}
  </>;
}

export function GridReadout({ reading, settled, pair }: GridReadoutProps) {
  const cell = settled ? reading : null;
  const { a, b } = GRID_LABELS[pair];
  return <div className="grid-readout">
    <strong>At this map cell · 20 km</strong>
    <div className="grid-readout-result" aria-live="polite" aria-atomic="true">
      {cell?.state === "withheld" && <p>No estimates: {cell.reason}.</p>}
      {cell?.state === "valid" && <>
        <p>Approx. elapsed times and depths</p>
        <dl className="grid-readout-values">
          <div><dt>{a.name}</dt><dd>{elapsed(cell.aSeconds)} · {depth.format(cell.aDepthM)} m</dd></div>
          <div><dt>{b.name}</dt><dd>{elapsed(cell.bSeconds)} · {depth.format(cell.bDepthM)} m</dd></div>
        </dl>
        {gapReadout(cell, pair)}
      </>}
    </div>
  </div>;
}
