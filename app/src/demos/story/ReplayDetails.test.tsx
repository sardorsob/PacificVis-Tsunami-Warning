import { renderToStaticMarkup as render } from "react-dom/server";
import { expect, it } from "vitest";
import release from "../../../../artifacts/releases/story-jma-replay-v1.json";
import { ReplayDetails } from "./ReplayDetails";

it("keeps all 201 JMA reports on their own clock, including ties, late reports and rewind", () => {
  let total = 0, instants = 0;
  for (const [eventId, event] of Object.entries(release.events)) {
    const show = (t: number) => render(<ReplayDetails display={{eventId}} t={t}/>);
    const stamps = new Set(event.reports.map(r => r.seconds));
    total += event.reports.length;
    instants += stamps.size;
    for (const s of stamps) {
      const html = show(s/3600);
      expect(html.match(/data-reached="yes"/g)?.length).toBe(event.reports.filter(r => r.seconds<=s).length);
      expect(html.match(/data-latest="yes"/g)?.length).toBe(event.reports.filter(r => r.seconds===s).length);
    }
    expect(show(0)).not.toContain('data-reached="yes"');
    expect(show(30)).toContain("JMA origin");
  }
  expect([total,instants]).toEqual([201,186]);
  expect(render(<ReplayDetails display={{eventId:"other"}} t={1}/>)).toBe("");
});

it("replays off-map times without drawing a point or losing simultaneous reports", () => {
  const offMap = ["A","B"].map(label=>({label,minutes:60,key:label}));
  const show = (t: number) => render(<ReplayDetails display={{offMap}} t={t}/>);
  expect(show(1)).toContain("2 of 2");
  expect(show(1)).not.toContain("<svg");
  expect(show(0)).toContain("0 of 2");
});
