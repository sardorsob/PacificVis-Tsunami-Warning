import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { eventsIndex, localFetch } from "../integration-data";
import { loadArrivals, shownArrivals } from "./arrivals";
import { reportRulers } from "./ReportRuler";

it("aligns Hilo and Kawaihae on one UTC scale, showing only their own NTWC source rows", async () => {
  const entry = eventsIndex.events.find(e => e.event_id === "us20003k7a")!;
  const arrivals = shownArrivals(await loadArrivals(entry, undefined, localFetch));
  const { ruler, closeUp } = reportRulers(arrivals, "1617760", "1617433");
  expect(closeUp).toEqual({ start: Date.parse("2015-09-17T12:00:00Z"), end: Date.parse("2015-09-17T18:00:00Z") });
  const a = renderToStaticMarkup(ruler("1617760")), b = renderToStaticMarkup(ruler("1617433"));
  for (const html of [a, b]) {
    expect(html).toContain("13:00");
    expect(html).toContain("14:00");
    expect(html).toContain(">2015-09-17<");
    expect(html).toContain("UTC");
    expect(html).not.toContain("NCEI");
  }
  expect(a).toContain("13:09");
  expect(a).toContain("13:20");
  expect(a).toContain("reported 11 min after the published estimate");
  expect(a).toContain("1309 (260)");
  expect(a).toContain("1320 (260)");
  expect(a).toContain("us20003k7a:1:94");
  expect(b).toContain("13:40");
  expect(b).toContain("No estimate listed");
  expect(b).toContain("1340 (260)");
  expect(b).toContain("us20003k7a:1:96");
  expect(b).not.toContain("13:09");
  expect(b).not.toContain("<path");
  const positions = (html: string) => [...html.matchAll(/<circle[^>]* cx="([\d.]+)%"/g)].map(m => Number(m[1]));
  expect(positions(a)[0]).toBeCloseTo(100 / 3);
  expect(positions(b)[0]).toBeCloseTo(200 / 3);
  const { ruler: swapped } = reportRulers(arrivals, "1617433", "1617760");
  expect(renderToStaticMarkup(swapped("1617433"))).toBe(b);
});
