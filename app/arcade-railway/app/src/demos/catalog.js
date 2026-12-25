// @ts-check
// Only fields from the public catalog. Both the map and the HTML directory use this search.
/** @typedef {{id:string, label:string, utc:string, family:string, modes:string[]}} LocationEntry */

/** @type {Record<string,string>} */
export const families = {
  standard: "Standard travel time",
  point: "Earthquake point only",
  component: "Single component",
  depth: "Depth only",
};
/** @type {Record<string,string>} */
export const modes = {
  product: "Grid products", scale: "Resolution", source: "Starting cell",
  bathymetry: "Bathymetry at 6′", fine: "Fine grids 2′", coastal: "Coastal 4′",
  point: "Point source 2′", depth: "Offshore depth",
};

/** @param {string} text */
function fold(text) {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
    .replace(/['’‘]/g, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}

/** @param {LocationEntry} event */
export function eventPath(event) {
  const place = fold(event.label).replaceAll(" ", "-");
  const clock = event.utc.slice(11,19).replaceAll(":", "");
  return `/events/${event.utc.slice(0,10)}-${place}-${clock}/`;
}

/** @param {string} id */
export function mapPath(id) {
  return "/demos.html?view=explore&event=" + encodeURIComponent(id);
}

/** @param {LocationEntry} event */
export function instant(event) {
  return event.utc.slice(0, 16).replace("T", " ") + " UTC";
}

const monthFormat = new Intl.DateTimeFormat("en", {timeZone:"UTC", month:"long"});

/** @param {LocationEntry} e */
function terms(e) {
  const [year, month, day] = e.utc.slice(0,10).split("-");
  const monthName = monthFormat.format(new Date(e.utc));
  const aliases = [
    /, (Alaska|California)$/.test(e.label) && "United States USA US",
    e.label.includes("Papua New Guinea") && "PNG",
    e.label.includes("New Zealand") && "NZ",
    e.id === "official20110311054624120_30" && "Great East Japan",
    e.label.includes("Haida Gwaii") && "British Columbia BC",
  ].filter(Boolean);
  return fold([e.label, ...aliases, year, month, day, Number(day), monthName,
    families[e.family], e.family === "depth" ? "seafloor" : "travel time modeled estimate",
    ...e.modes.map(mode => modes[mode]), "ETOPO GEBCO"].join(" ")).split(" ");
}

/**
 * IDs match in full so digit fragments in a USGS ID never act as calendar years.
 * @template {LocationEntry} T
 * @param {T[]} events
 * @param {string} query
 * @param {string} [family]
 * @param {string} [mode]
 * @returns {T[]}
 */
export function findEvents(events, query, family = "", mode = "") {
  const date = query.match(/\b\d{4}-\d{2}(?:-\d{2})?\b/)?.[0];
  const tokens = fold(date ? query.replace(date, "") : query).split(" ").filter(word =>
    word && !["pacific","earthquake","earthquakes","tsunami","tsunamis","atlas","map","maps"].includes(word));
  const id = query.trim().toLowerCase();
  return events.filter(e => {
    if (date && !e.utc.startsWith(date)) return false;
    if (family === "travel" ? e.family === "depth" : family && e.family !== family) return false;
    if (mode && !e.modes.includes(mode)) return false;
    if (id === e.id.toLowerCase() || !tokens.length) return true;
    const words = terms(e);
    return tokens.every(token => words.some(word =>
      (token.length <= 2 || /^\d+$/.test(token)) ? word === token : word.startsWith(token)));
  });
}
