import { useRef, useState } from "react";
import { events } from "../publicData";
import { eventPath, families, findEvents, instant, mapPath, modes } from "../catalog.js";
import "./EventSearch.css";

export function EventSearch() {
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [family, setFamily] = useState("");
  const [mode, setMode] = useState("");
  const results = findEvents(events, query, family, mode);
  const reset = () => {
    setQuery(""); setFamily(""); setMode("");
    input.current?.focus();
  };
  return <>
    <button type="button" className="atlas-find" aria-haspopup="dialog" onClick={() => {
      dialog.current?.showModal();
      input.current?.focus();
    }}>
      <svg aria-hidden="true" width="15" height="15" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2.5">
        <circle cx="8" cy="8" r="6"/><path d="m13 13 6 6"/>
      </svg>Search
    </button>
    <dialog ref={dialog} className="atlas-guide atlas-search" aria-labelledby="find-title"
      onKeyDown={e => e.stopPropagation()}>
      <header><span id="find-title">FIND AN EVENT</span>
        <button type="button" onClick={() => dialog.current?.close()}>Close</button>
      </header>
      <form role="search" onSubmit={e => {
        e.preventDefault();
        if (results.length === 1) location.assign(mapPath(results[0].id));
        else dialog.current?.querySelector<HTMLAnchorElement>(".find-map")?.focus();
      }}>
        <input type="search" ref={input} value={query} onChange={e => setQuery(e.target.value)}
          onKeyDown={e => {
            if (e.key === "ArrowDown") {
              e.preventDefault();
              dialog.current?.querySelector<HTMLAnchorElement>(".find-map")?.focus();
            }
          }}
          maxLength={128} aria-label="Find by place, date or event ID" placeholder="Place, date or event ID"/>
        <div className="find-filters">
          <select value={family} onChange={e => setFamily(e.target.value)} aria-label="Map type">
            <option value="">All map types</option>
            <option value="travel">All travel times</option>
            {Object.entries(families).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </select>
          <select value={mode} onChange={e => setMode(e.target.value)} aria-label="Grid comparison">
            <option value="">All comparisons</option>
            {Object.entries(modes).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </select>
        </div>
        <div className="find-count">
          <span role="status">{results.length} of {events.length} events</span>
          <button type="button" onClick={reset}>Clear</button>
        </div>
      </form>
      {results.length === 0 && <p>No matches. Try a place or year, or clear the filters.</p>}
      <ul className="find-list" key={JSON.stringify([query, family, mode])}>
        {results.map(e => <li key={e.id}>
          <a className="find-map" href={mapPath(e.id)} onKeyDown={key => {
            if (key.key !== "ArrowUp" && key.key !== "ArrowDown") return;
            key.preventDefault();
            const row = key.currentTarget.parentElement!;
            const next = key.key === "ArrowDown" ? row.nextElementSibling : row.previousElementSibling;
            if (next) next.querySelector("a")?.focus();
            else if (key.key === "ArrowUp") input.current?.focus();
          }}>
            <strong>{e.label}</strong>
            <span>{instant(e)}</span>
            <span>{families[e.family]}</span>
          </a>
          <a href={eventPath(e)} aria-label={`Details for ${e.label}, ${instant(e)}`}>Details</a>
        </li>)}
      </ul>
      <a href="/events/">Browse the event directory →</a>
    </dialog>
  </>;
}
