import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { RecoveredEvidence } from "./RecoveredEvidence";
import type { RecoveredEvent } from "./recoveredEvidenceData";

const candidate: RecoveredEvent = {
  offshore: [6, 9], coastal: [0, 3], legacy: [0, 0],
  jma: { match: "candidate", originUtc: "2001-01-01T00:00:18.630000+00:00", minute: 5, hour: 2, day: 4, blank: 1,
    excluded: 8, bins: Array.from({ length: 30 }, (_, h) => h === 0 ? 3 : h === 29 ? 1 : 0) },
};

vi.mock("./recoveredEvidenceData", () => ({
  recoveredEvidence: (eventId: string): RecoveredEvent | undefined => {
    switch (eventId) {
      case "example": return candidate;
      case "no-match": return { ...candidate, jma: { ...candidate.jma, match: "no_match", originUtc: null } };
      case "outside": return { ...candidate, jma: { ...candidate.jma, match: "outside_1997_2022", originUtc: null } };
      case "empty": return { ...candidate, jma: { ...candidate.jma,
        minute: 0, hour: 0, day: 0, blank: 0, excluded: 0, bins: Array<number>(30).fill(0) } };
      default: return undefined;
    }
  },
}));

const render = (eventId: string) => renderToStaticMarkup(<RecoveredEvidence eventId={eventId}/>);

describe("selected-event recovered evidence", () => {
  it("shows only the selected event's reviewed archive availability", () => {
    expect(render("missing")).toBe("");
    const html = render("example");
    expect(html).toContain("Selected-event evidence");
    for (const phrase of ["6 of 9", "0 of 3", "No eligible files", "not evidence of a tsunami signal or station continuity"]) {
      expect(html).toContain(phrase);
    }
  });

  it("provides JMA's native-time histogram and equivalent text, distinct from precision totals", () => {
    const html = render("example");
    for (const phrase of [
      "Japan Meteorological Agency", "2001-01-01 00:00:18.63 UTC", "5 minute-level", "2 hour-only", "4 day-only", "1 blank",
      "8 instrument reports excluded", "Hours since JMA origin", 'type="range"', 'min="0"', 'max="29"',
      "0 to &lt;1 h: 3 reports", "29 to &lt;30 h: 1 report", "All other hours: 0 reports", "not unique stations or verified wave onsets",
    ]) expect(html).toContain(phrase);
  });

  it.each([
    ["no-match", "No event match was found"],
    ["outside", "Outside the screened JMA bulletin years"],
    ["empty", "Candidate match, but the bulletin lists no instrument reports"],
  ])("distinguishes the %s JMA state without a chart", (eventId, message) => {
    const html = render(eventId);
    expect(html).toContain(message);
    expect(html).not.toContain('type="range"');
  });
});
