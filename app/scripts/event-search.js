// Keep every guide reachable when scripting is unavailable.
const search = document.querySelector("#event-search");
const statusLine = document.querySelector("#matches");
const normalize = text => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
const entries = Array.from(document.querySelectorAll(".directory li"), item => ({
  item,
  text: normalize(item.innerText + " " + item.querySelector("a").pathname),
}));
search.addEventListener("input", () => {
  const words = normalize(search.value.trim()).split(/\s+/);
  let count = 0;
  for (const { item, text } of entries) {
    item.hidden = !words.every(word => text.includes(word));
    if (!item.hidden) count++;
  }
  statusLine.textContent = count ? `${count} of ${entries.length} events` : "No matches. Try another place or year.";
});
search.closest("label").hidden = false;
search.dispatchEvent(new Event("input"));
