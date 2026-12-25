import { useState } from "react";
import land from "./demos/story/land-110m.svgpath?raw";
import relief from "./demos/story/relief.webp";

// Rounded screen positions from the atlas Equal Earth projection, in 10 km units.
const places = [
  { id: "official20110311054624120_30", name: "Tōhoku", country: "Japan", date: "11 March 2011",
    x: -495, y: -473, title: "Start at the star",
    text: "The star marks the earthquake’s epicentre. The clock starts at the earthquake, even though the ocean can keep moving for hours." },
  { id: "official20100227063411530_30", name: "Maule", country: "Chile", date: "27 February 2010",
    x: 757, y: 448, title: "Read the travel clock",
    text: "In the open ocean, long waves generally move faster through deeper water. The atlas estimates travel time. A travel time tells you neither wave height nor when a warning was issued." },
  { id: "us10006jbi", name: "Gisborne", country: "New Zealand", date: "1 September 2016",
    x: -180, y: 462, title: "Compare two estimates",
    text: "A grid divides the seafloor into cells. Different depths can change the estimated time at the same spot. A small difference means the estimates agree, even if both miss the observation." },
];

export function App() {
  const [active, setActive] = useState(0);
  const place = places[active];
  const atlas = import.meta.env.VITE_ATLAS_URL;
  return <main>
    <header><p>FIELD GUIDE　 /　 1996–2018</p><h1>Tsunami Propagation Explorer</h1></header>
    <figure>
      <svg viewBox="-990 -735 2070 1410" role="img" aria-label={`Pacific Ocean, centred on 160° west. Selected earthquake near ${place.name}, ${place.country}.`}>
        <defs><clipPath id="land"><path d={land} transform="scale(.0001)" clipRule="evenodd"/></clipPath></defs>
        <path d={land} transform="scale(.0001)" fill="#c5dae3" fillRule="evenodd"/>
        <image href={relief} x="-1730" y="-850" width="3460" height="1700" clipPath="url(#land)" preserveAspectRatio="none"/>
        {places.map((p,i)=><g key={p.id} transform={`translate(${p.x} ${p.y})`}>
          {active===i && <circle r="98" fill="#65f3eb33" stroke="#65f3eb" strokeWidth="7"/>}
          <path d="M0 -46 11 -14 45 -14 18 6 28 39 0 19 -28 39 -18 6 -45 -14 -11 -14Z" fill={active===i?"#ffbf4b":"#fff4d5"} stroke="#07162d" strokeWidth="5"/>
          <text y="-126" textAnchor="middle" fill="white" stroke="#07162d" strokeWidth="13" paintOrder="stroke" fontSize="62">{p.name}</text>
        </g>)}
      </svg>
      <figcaption>USGS ComCat · Natural Earth · NOAA ETOPO2v2c (2006)</figcaption>
    </figure>
    <section>
      <nav aria-label="Earthquake examples">{places.map((p,i)=><button key={p.id} aria-pressed={active===i} onClick={()=>setActive(i)}>{p.name}</button>)}</nav>
      <div aria-live="polite" aria-atomic="true">
        <p>{place.country} · {place.date}</p><h2>{place.title}</h2><div>{place.text}</div>
      </div>
      {atlas && <a href={`${atlas}?view=explore&event=${place.id}`}>Explore {place.name} in the atlas →</a>}
    </section>
    <footer>Historical exploration only. Do not use for warnings, navigation or evacuation decisions.</footer>
  </main>;
}
