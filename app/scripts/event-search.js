import { families, findEvents, modes } from "./catalog.js";

const form = document.querySelector("form");
const status = document.querySelector('[role="status"]');
const rows = [...document.querySelectorAll(".directory li")].map(row => ({
  row,
  id: row.dataset.id,
  family: row.dataset.family,
  modes: row.dataset.modes.split(" "),
  label: row.querySelector("strong").textContent,
  utc: row.querySelector("time").dateTime,
}));
const { q, family, mode } = form.elements;
for (const [id, label] of Object.entries(families)) family.add(new Option(label, id));
for (const [id, label] of Object.entries(modes)) mode.add(new Option(label, id));

function update() {
  const matches = new Set(findEvents(rows, q.value, family.value, mode.value));
  for (const entry of rows) entry.row.hidden = !matches.has(entry);
  status.textContent = matches.size ? `${matches.size} of ${rows.length} events` :
    "No matches. Try another place, year or comparison, or clear the filters.";
}
form.hidden = false;
form.addEventListener("input", update);
form.addEventListener("reset", () => {
  requestAnimationFrame(update);
  q.focus();
});
form.addEventListener("submit", event => {
  event.preventDefault();
  document.querySelector(".directory li:not([hidden]) a")?.focus();
});
window.addEventListener("pageshow", update);
update();
