import { test } from "vitest";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { eventPath, findEvents, mapPath } from "../arcade-railway/app/src/demos/catalog.js";

const {events} = JSON.parse(readFileSync(new URL("../atlas/screened.json", import.meta.url)));
const ids = (...args) => findEvents(events, ...args).map(e => e.id);

test("discovery uses public identity, geographic aliases and complete dates", () => {
  const tohoku = ["official20110311054624120_30"];
  for (const term of ["2011 Japan tsunami", "Tōhoku", "To\u0304hoku", "TOHOKU", "2011-03-11",
    "March 11 2011", "11 Mar 2011", "Japan 2011 Tohoku", "Great East Japan", tohoku[0]]) {
    assert.deepEqual(ids(term), tohoku, term);
  }
  assert.deepEqual(ids("2011-11-03 Tohoku"), []);
  assert.deepEqual(ids("2011-03 Tohoku"), ["official20110311054624120_30"]);
  assert.deepEqual(ids("Chile 2010"), ["official20100227063411530_30"]);
  assert.deepEqual(ids("Aitape"), ["usp0008rpa", "usp000bbpf"]);
  assert.deepEqual(ids("Aitape PNG 2002"), ["usp000bbpf"]);
  assert.deepEqual(ids("Shingu 2004-09-05"), ["usp000d3ka", "usp000d3mb"]);
  assert.equal(ids("Kirakira").length, 4);
  assert.equal(ids("Kirakira 2014").length, 2);
  assert.equal(ids("port vila").length, 2);
  assert.equal(ids("ohonua").length, 1);
  assert.equal(ids("cuyutlan").length, 1);
  assert.equal(ids("usa").length, 11);
  assert.deepEqual(ids("usp000bbpf"), ["usp000bbpf"]);
  assert.deepEqual(ids("Sanriku 2026"), ["us6000sri7"]);
  assert.equal(ids("Kamchatka 2025").length, 3);
  assert.equal(ids("Kermadec 2021-03-04").length, 2);
  assert.deepEqual(ids("9419750"), []);
  assert.deepEqual(ids("Crescent City"), []);
  assert.equal(ids("  ").length, 106);
});

test("search filters respect the scientific families and combine with grid mode", () => {
  assert.equal(ids("", "travel").length, 97);
  assert.equal(ids("", "depth").length, 9);
  assert.equal(ids("", "point").length, 4);
  assert.equal(ids("", "component").length, 2);
  assert.equal(ids("", "standard", "fine").length, 91);
  assert.deepEqual(ids("Haida Gwaii", "travel"), []);
  assert.deepEqual(ids("Haida Gwaii", "depth"), ["usp000juhz"]);
  assert.deepEqual(ids("Aitape", "point", "fine"), []);
  assert.deepEqual(ids("Aitape","standard","coastal"), ["usp000bbpf"]);
  assert.equal(ids("depth only").length, 9);
  assert.equal(ids("travel time").length, 97);
  assert.equal(ids("2011").length, events.filter(e => e.utc.startsWith("2011")).length);
});

test("all locations have unique paths and keep the map's original share format", () => {
  assert.equal(new Set(events.map(eventPath)).size, 106);
  assert.equal(eventPath(events.find(e => e.label.startsWith("Tōhoku"))),
    "/events/2011-03-11-tohoku-japan-054624/");
  for (const e of events) {
    assert.deepEqual(ids(e.id), [e.id]);
    assert.ok(ids(e.label+" "+e.utc.slice(0,10)).includes(e.id));
    assert.match(eventPath(e), /^\/events\/\d{4}-\d{2}-\d{2}-[a-z0-9-]+-\d{6}\/$/);
    assert.equal(mapPath(e.id), "/demos.html?view=explore&event="+e.id);
  }
});
