// Coastal station IDs, not fuzzy matches on archive spelling or coordinates.
// NOAA CO-OPS historicwl registry (2026-10-31): locality and state, retaining
// island names outside the states. IOC station codes: saip and valp.
const stationNames = new Map<string, string>([
  ["1611400", "Nawiliwili, HI, US"],
  ["1612340", "Honolulu, HI, US"],
  ["1612480", "Mokuoloe, HI, US"],
  ["1615680", "Kahului, HI, US"],
  ["1617433", "Kawaihae, HI, US"],
  ["1617760", "Hilo, HI, US"],
  ["1619910", "Sand Island, Midway Islands"],
  ["1770000", "Pago Pago, American Samoa"],
  ["1820000", "Kwajalein, Marshall Islands"],
  ["1890000", "Wake Island, Pacific Ocean"],
  ["9410170", "San Diego, CA, US"],
  ["9410230", "La Jolla, CA, US"],
  ["9410660", "Los Angeles, CA, US"],
  ["9410840", "Santa Monica, CA, US"],
  ["9411340", "Santa Barbara, CA, US"],
  ["9412110", "Port San Luis, CA, US"],
  ["9413450", "Monterey, CA, US"],
  ["9414290", "San Francisco, CA, US"],
  ["9414750", "Alameda, CA, US"],
  ["9414863", "Richmond, CA, US"],
  ["9415020", "Point Reyes, CA, US"],
  ["9416841", "Arena Cove, CA, US"],
  ["9418767", "North Spit, CA, US"],
  ["9419750", "Crescent City, CA, US"],
  ["9431647", "Port Orford, OR, US"],
  ["9432780", "Charleston, OR, US"],
  ["9435380", "South Beach, OR, US"],
  ["9437540", "Garibaldi, OR, US"],
  ["9439040", "Astoria, OR, US"],
  ["9440910", "Toke Point, WA, US"],
  ["9441102", "Westport, WA, US"],
  ["9442396", "La Push, WA, US"],
  ["9443090", "Neah Bay, WA, US"],
  ["9444090", "Port Angeles, WA, US"],
  ["9444900", "Port Townsend, WA, US"],
  ["9450460", "Ketchikan, AK, US"],
  ["9451054", "Port Alexander, AK, US"],
  ["9451600", "Sitka, AK, US"],
  ["9452210", "Juneau, AK, US"],
  ["9452634", "Elfin Cove, AK, US"],
  ["9453220", "Yakutat, AK, US"],
  ["9454050", "Cordova, AK, US"],
  ["9454240", "Valdez, AK, US"],
  ["9455090", "Seward, AK, US"],
  ["9455500", "Seldovia, AK, US"],
  ["9457292", "Kodiak Island, AK, US"],
  ["9457804", "Alitak, AK, US"],
  ["9459450", "Sand Point, AK, US"],
  ["9459881", "King Cove, AK, US"],
  ["9461380", "Adak Island, AK, US"],
  ["9461710", "Atka, AK, US"],
  ["9462450", "Nikolski, AK, US"],
  ["9462620", "Unalaska, AK, US"],
  ["9464212", "Village Cove, AK, US"],
  ["saip", "Saipan, Northern Mariana Islands"],
  ["valp", "Valparaíso, Chile"],
]);

const regions = new Map([
  ["ALASKA", "AK, US"], ["AK", "AK, US"], ["CALIFORNIA", "CA, US"], ["CA", "CA, US"],
  ["HAWAII", "HI, US"], ["HI", "HI, US"], ["OREGON", "OR, US"], ["OR", "OR, US"],
  ["WASHINGTON", "WA, US"], ["WA", "WA, US"], ["BRITISH COLUMBIA", "BC, Canada"],
  ["BC", "BC, Canada"], ["B.C.", "BC, Canada"],
  ["NZ", "New Zealand"], ["N.Z.", "New Zealand"], ["USA", "US"],
  ["JP", "Japan"], ["AU", "Australia"], ["PNG", "Papua New Guinea"],
  ["PH", "Philippines"], ["FJ", "Fiji"], ["TO", "Tonga"], ["VU", "Vanuatu"],
  ["KI", "Kiribati"], ["SI", "Solomon Islands"], ["PF", "French Polynesia"],
]);

/** Reports and event labels describe places, not necessarily the station nearest to them. */
export function displayPlace(source: string): string {
  const clean = source.replace(/[_\s]+/g, " ").replace(/\s*,\s*/g, ", ").trim()
    .replace(/([^,]) HI$/, "$1, HI").replace(/\. NZ$/, ", NZ");
  const label = clean === clean.toUpperCase()
    ? clean.replace(/\b[A-Z]{2,}\b/g, word => {
      if (word === "OF") return "of";
      if (/^(BPR|DART|ETD|NM|[NS][EW]|WSW|WNW|SSW)$/.test(word) || (word.length <= 3 && regions.has(word))) return word;
      return word[0] + word.slice(1).toLowerCase();
    }) : clean;
  // An offshore instrument's bearing from a city is not a state assignment.
  if (/\bBPR\b/.test(label)) return label;
  const parts = label.split(", ");
  const region = regions.get(parts.at(-1)!.toUpperCase());
  if (!region || parts.length < 2) return label;
  parts.pop();
  if (parts.length > 1 && regions.get(parts.at(-1)!.toUpperCase()) === region) parts.pop();
  return [...parts, region].join(", ");
}

/** View only, after validation. Keep the exact published name for Rows & sources. */
export function namedStation<T extends { station_id: string; name: string }>(station: T) {
  const name = stationNames.get(station.station_id) ?? displayPlace(station.name);
  return name === station.name ? station : { ...station, source_name: station.name, name };
}
