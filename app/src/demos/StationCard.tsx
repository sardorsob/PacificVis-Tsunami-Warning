import { RecordChart, RecordValues, SliceChart, SliceWindow } from "./RecordChart";
import { PairedCoverage, SliceSupport, SupportView, sliceCounts } from "./SupportView";
import { safeSourceUrl } from "./loader";
import { isSlice } from "./slices";
import { ClockNote, kindLabel } from "./story/StationNote";
import type { ReactNode } from "react";
import type { AnySelection, ProductKey } from "./types";

export type StationCardProps = {
  selection: AnySelection; role: "selected" | "pinned"; windowId: string; productKey: ProductKey;
  /** The shared clock: a time on the record, never an arrival pick. */
  cursorMs?: number;
  closeUp?: { start: number; end: number };
  onOpenEvidence: (stationId: string) => void; onRetryStation: (stationId: string) => void;
  /** Shown under the header whatever the record's state (Station lens: the station's three-clocks strip). */
  clocks?: ReactNode;
  onSwap?: () => void;
  /** Station lens: identity → chart → short support summary → evidence actions, so the card fits its arm; the window, exact first/last values, full
   * support and provenance move into one disclosure. */
  compact?: boolean;
};
/** One station's full record on the shared clock: chart, gap support and source. Hook-free, so tests can walk it. */
export function StationCard({ selection, role, windowId, productKey, cursorMs, closeUp, onOpenEvidence, onRetryStation, clocks, onSwap, compact = false }: StationCardProps) {
  const { station, status, error } = selection, ready = status === "ready" && selection.records !== null, url = safeSourceUrl(station.source.url);
  const tag = role === "selected" ? "A" : "B", small = compact ? { compact, height: 140 } : {};
  // A schema-2 bundle has no publisher, title, time basis or horizontal datum: those lines are left out, not filled in.
  const body = !ready ? null : isSlice(selection) ? <>
    <SliceChart station={selection.station} records={selection.records!} role={role} cursorMs={cursorMs} closeUp={closeUp} {...small}/>
    {compact ? <SliceSupport station={selection.station} records={selection.records!} compact/>
      : <PairedCoverage station={selection.station} records={selection.records!}/>}
  </> : <>
    <RecordChart station={selection.station} records={selection.records!} windowId={windowId} productKey={productKey} role={role} cursorMs={cursorMs} {...small}/>
    {cursorMs !== undefined && <ClockNote s={selection} windowId={windowId} cursorMs={cursorMs}/>}
    <SupportView station={selection.station} records={selection.records!} windowId={windowId} productKey={productKey} cursorMs={cursorMs} compact={compact}/>
  </>;
  const source = isSlice(selection) ? <p>{selection.station.units} · vertical datum {selection.station.vertical_datum} · {selection.station.sources ? `${selection.station.sources.length} archive files (see Rows & sources)` : `source ${selection.station.source.source_id}`}.
    Plotted in UTC; source QC retained and never used to filter.</p> : <>
    <p>Source: {selection.station.source.publisher} · {selection.station.source.title}</p>
    <p>Source time basis: {selection.station.time_basis}; verified observations plotted in UTC. Vertical datum: {selection.station.vertical_reference}; horizontal datum:
      {" "}{selection.station.horizontal_datum}. Source QC retained; empty flags do not certify QC pass.</p></>;
  const more = compact && <details className="story-card__more"><summary>Details</summary>
    {ready && (isSlice(selection) ? <><SliceWindow w={selection.records!.window}/><SliceSupport station={selection.station} records={selection.records!}/></>
      : <><RecordValues records={selection.records!} windowId={windowId} productKey={productKey}/>
        <SupportView station={selection.station} records={selection.records!} windowId={windowId} productKey={productKey} cursorMs={cursorMs}/></>)}
    {source}</details>;
  return <article className={`story-card story-card--${role}`} aria-label={`${role === "selected" ? "Selected" : "Pinned reference"}: ${station.name}`}>
    <header className="story-card__head"><span className={`story-tag story-tag--${tag.toLowerCase()}`}>{tag}</span>
      <h2>{station.name} <span>{station.station_id}</span></h2>
      {onSwap && <button type="button" className="story-lens-focus" aria-label={`Make ${station.name} primary`}
        aria-describedby="story-b-location" onClick={onSwap}>Make primary</button>}
      {(compact || !ready || !isSlice(selection)) && <p>{kindLabel(station)}</p>}</header>
    {clocks}
    {ready ? body : status === "error" ? <div className="story-card__error" role="alert"><p>{station.name}: {error}</p>
      <button type="button" aria-label={`Retry ${station.name}`} onClick={() => onRetryStation(station.station_id)}>Retry {station.name}</button></div>
      : <p className="story-card__loading" role="status">Loading and verifying {station.name} records…</p>}
    <footer className="story-card__source">
      {!compact && (ready && isSlice(selection) ? <details className="story-card__more">
        <summary>Coverage &amp; source details</summary>
        <p>Coverage rule {selection.station.coverage_rule_id} · longest supported stretch {selection.station.longest_supported_minutes.toLocaleString("en-US")} min</p>
        <p>{sliceCounts(selection.records!.counts)}</p>
        {source}
      </details> : source)}
      <div>{url ? <a href={url} target="_blank" rel="noopener noreferrer">{isSlice(selection) ? selection.station.sources ? "First file ↗" : "Source file ↗" : "Publisher record ↗"}</a> : <span>Source link unavailable; provenance retained.</span>}
        <button type="button" aria-label={`Rows & sources: ${station.name}`} disabled={!ready} onClick={() => onOpenEvidence(station.station_id)}>
          Rows &amp; sources</button>{more}</div>
    </footer>
  </article>;
}
export const NoReference = () => <article className="story-card story-card--empty" aria-label="Pinned reference: none">
  <h2>No reference pinned</h2><p>Pick a B station to compare its record on the same clock. Heights stay station-local.</p></article>;
