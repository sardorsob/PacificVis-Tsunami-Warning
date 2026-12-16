import release from "../../../../artifacts/releases/story-recovered-evidence-v1.json";

type Search = [numeric: number, screened: number];
export type RecoveredEvent = {
  offshore: Search;
  coastal: Search;
  legacy: Search;
  jma: {
    match: "candidate" | "no_match" | "outside_1997_2022";
    originUtc: string | null;
    minute: number;
    hour: number;
    day: number;
    blank: number;
    excluded: number;
    bins: number[];
  };
};

// A single reviewed build input, never joined to the station records or the playback clock.
const permitted = release.release_id === "story-recovered-evidence-v1" && release.decision === "D-032"
  && release.use === "internal_archive_counts_and_jma_hour_bins_only"
  && release.public_release_allowed === false && release.physical_arrival_records_released === 0
  && release.arrival_comparison_allowed === false;

export function recoveredEvidence(eventId: string): RecoveredEvent | undefined {
  if (!permitted || release.jma_reported_hour_bins_display_allowed !== true
      || release.archive_search_counts_display_allowed !== true
      || !Object.hasOwn(release.events, eventId)) return undefined;
  return release.events[eventId as keyof typeof release.events] as RecoveredEvent;
}
