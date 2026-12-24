import { expect, it } from "vitest";
import { displayPlace } from "./placeNames";

it.each([
  ["Fox Islands, Alaska", "Fox Islands, AK, US"],
  ["SAN FRANCISCO, CA", "San Francisco, CA, US"],
  ["Hilo, Hawaii, HI", "Hilo, HI, US"],
  ["Crescent City, Ca", "Crescent City, CA, US"],
  ["Santa_Cruz,_Galapagos_Ecuador", "Santa Cruz, Galapagos Ecuador"],
  ["TOFINO (CLAYOQUOT),BRITISH COLUMBIA", "Tofino (Clayoquot), BC, Canada"],
  ["D46411 BPR, NW OF SAN FRANCISCO, CA", "D46411 BPR, NW of San Francisco, CA"],
  ["Tōhoku, Japan", "Tōhoku, Japan"],
  ["LA JOLLA, CA", "La Jolla, CA, US"],
  ["Honolulu HI", "Honolulu, HI, US"],
  ["Lottin Point, N.Z.", "Lottin Point, New Zealand"],
  ["IWAKISHI ONAHAMA", "Iwakishi Onahama"],
  ["PORT ORFORD, OR", "Port Orford, OR, US"],
  ["Hilo, HI, US", "Hilo, HI, US"],
  ["Nuku'alofa, Tonga", "Nuku'alofa, Tonga"],
  ["Unknown_Islet", "Unknown Islet"],
])("formats %s without guessing a station", (source, expected) => {
  expect(displayPlace(source)).toBe(expected);
  expect(displayPlace(expected)).toBe(expected);
});
