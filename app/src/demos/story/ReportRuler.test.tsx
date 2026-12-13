import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { BEFORE_ORIGIN, AFTER_CLOCK, type StoryArrivals } from "./arrivals";
import { reportRulers } from "./ReportRuler";

const example = () => JSON.parse(readFileSync(new URL("../../../../docs/data/examples/story-arrivals.example.json", import.meta.url), "utf8")) as StoryArrivals;
const aId = "0000001", bId = "0000002";
const htmlFor = (file: StoryArrivals | null, id = aId) => renderToStaticMarkup(reportRulers(file, aId, bId).ruler(id));

it("does not show unpermitted times or treat a nearby or NCEI record as an exact NTWC match", () => {
  const file = example();
  expect(htmlFor(null)).toBe("");
  expect(renderToStaticMarkup(reportRulers(file, aId, null).ruler(aId))).toBe("");
  expect(renderToStaticMarkup(reportRulers(file, "", bId).ruler(bId))).toBe("");
  expect(reportRulers(file, aId, null).closeUp).toBeUndefined();
  const bay = file.places.find(p => p.record?.station_id === bId)!;
  file.reports.push({ ...file.reports[0], report_id: "nearby NTWC row", site_id: bay.site_id });
  expect(htmlFor(file, bId)).toBe("");
  bay.record = { station_id: bId, link: "same_provider_id" };
  const html = htmlFor(file, bId);
  expect(html).toContain("nearby NTWC row");
  expect(html).not.toContain("example-ncei");
  expect(htmlFor({ ...file, release: { ...file.release, reported_arrival_display_allowed: false } } as unknown as StoryArrivals)).toBe("");
});

it("preserves multiple NTWC rows and visible zero values without widening the scale for unplotted times", () => {
  const file = example();
  const first = file.reports[0];
  Object.assign(first, { estimate_utc: "2001-01-01T00:00:00Z", estimate_minutes: 0,
    reported_utc: "2001-01-01T00:00:00Z", reported_minutes: 0, reported_minus_estimate_minutes: 0 });
  file.reports.push({ ...first, report_id: "outside-window", estimate_minutes: -1, estimate_utc: "2000-12-31T23:59:00Z",
    reported_minutes: 1800, reported_utc: "2001-01-02T06:00:00Z", reported_minus_estimate_minutes: null });
  const html = htmlFor(file);
  expect(html).toContain('cx="0%"');
  expect(html).toContain("reported in the same minute as the published estimate");
  expect(html).toContain("01:00");
  expect(html).toContain("outside-window");
  expect(html).toContain(BEFORE_ORIGIN);
  expect(html).toContain(AFTER_CLOCK);
  expect(html.match(/<circle/g)).toHaveLength(1);
  expect(html.match(/<path/g)).toHaveLength(1);
  expect(html).toContain("2000-12-31 23:59 UTC");
  expect(html).toContain("2001-01-02 06:00 UTC");
});

it("uses both calendar dates when source times cross midnight, even if every time is outside the clock", () => {
  const file = example(), first = file.reports[0], second = file.reports[2];
  const point = file.places.find(p => p.site_id === second.site_id)!;
  point.record = { station_id: bId, link: "same_provider_id" };
  Object.assign(first, { estimate_minutes: 1439, estimate_utc: "2001-01-01T23:59:00Z",
    reported_minutes: 1441, reported_utc: "2001-01-02T00:01:00Z", reported_minus_estimate_minutes: 2 });
  Object.assign(second, { reported_minutes: 1442, reported_utc: "2001-01-02T00:02:00Z" });
  for (const id of [aId, bId]) {
    const html = htmlFor(file, id);
    expect(html).toContain("2001-01-01<br/>23:00");
    expect(html).toContain("2001-01-02<br/>01:00");
  }
  Object.assign(first, { estimate_minutes: 2840, estimate_utc: "2001-01-02T23:20:00Z",
    reported_minutes: 2900, reported_utc: "2001-01-03T00:20:00Z", reported_minus_estimate_minutes: 60 });
  Object.assign(second, { reported_minutes: 2902, reported_utc: "2001-01-03T00:22:00Z" });
  const unavailable = htmlFor(file);
  expect(unavailable).not.toContain("<svg");
  expect(unavailable).toContain("2001-01-02 23:20 UTC");
  expect(unavailable).toContain("2001-01-03 00:20 UTC");
});
