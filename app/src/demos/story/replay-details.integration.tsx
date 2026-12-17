import { it, expect } from "vitest";
import { eventsIndex, localFetch } from "../integration-data";
import { arrivalDisplay, loadArrivals } from "./arrivals";
import { renderToStaticMarkup } from "react-dom/server";
import { ReplayDetails } from "./ReplayDetails";

it("routes verified releases to their event without mapping any unplaced rows", async () => {
  let count=0, events=0, diagrams=0, total=0;
  for (const entry of eventsIndex.events) {
    const raw=await loadArrivals(entry,undefined,localFetch);
    if (!raw) continue;
    const display=arrivalDisplay(raw);
    const offMap=display.offMap ?? [];
    const html=renderToStaticMarkup(<ReplayDetails display={display} t={30}/>);
    if (offMap.length) {
      count+=offMap.length;
      events++;
      expect(html).toContain(`${offMap.length} of ${offMap.length} times reached`);
      const ids=new Set(display.marks.map(m=>m.key));
      expect(offMap.some(m=>ids.has(m.key+":ntwc"))).toBe(false);
    }
    if(html.includes("JMA station directory playback")) diagrams++;
    total+=html.match(/data-reached="yes"/g)?.length??0;
  }
  expect({events,count,diagrams,total}).toEqual({events:20,count:308,diagrams:16,total:201});
});
