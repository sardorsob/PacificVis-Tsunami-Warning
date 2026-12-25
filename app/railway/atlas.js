const el = id => document.getElementById(id);
const viewport=el('viewport');
function zoom(on){
  viewport.classList.toggle('closeup',on);
  el('zoom').setAttribute('aria-pressed',String(on));
  el('zoom').textContent=on?'Fit map':'Zoom in';
  if(on){
    const p=selection||active;
    viewport.scrollLeft=p.x*canvas.clientWidth/canvas.width-viewport.clientWidth/2;
    viewport.scrollTop=p.y*canvas.clientHeight/canvas.height-viewport.clientHeight/2;
  }
  draw();
}
el('zoom').onclick=()=>{if(data)zoom(!viewport.classList.contains('closeup'))};
const canvas=document.querySelector('canvas'), ctx=canvas.getContext('2d');
const mode=el('mode'), clock=el('clock'), list=el('list'), mobile=el('mobile');
const labels={
  bathymetry:['Bathymetry at 6′','ETOPO 6′','GEBCO 6′','Matched spacing. The ETOPO grid combines 3 × 3 cells.'],
  fine:['Fine grids at 2′','ETOPO 2′','GEBCO 2′','Both depth products use the same 2′ cell centers. GEBCO is filtered.'],
  scale:['Resolution','ETOPO 2′','ETOPO 6′','Coarsening ETOPO changes depth, cell centers and open routes.'],
  source:['Starting cell','Reference','North start','The second ETOPO 2′ simulation starts one row north of the reference.'],
  product:['Grid products','ETOPO 2′','GEBCO 6′','Both grid spacing and the depth product change.'],
  coastal:['Coastal grids','ETOPO 2′','ETOPO 4′','ETOPO 4′ combines wet 2 × 2 blocks. The starting center can shift.'],
  point:['Earthquake only','ETOPO 2′','GEBCO 2′','Matched 2′ point sources.'],
  depth:['Regional depth at 2′','ETOPO 2′','GEBCO 2′','Depth only. No travel-time estimate or regional wave simulation.']
};
const scope={
  usp0007jcu:'One Adak shock only. ',usp000h5np:'One Gizo shock only. ',
  official20010623203314130_33:'Distributed rupture omitted. No coarse source check. ',
  usp000gs2d:'First shock only. No coarse source check. ',
  usp000h2g9:'First shock only. The stronger later shock is excluded. ',
  usp0008rpa:'The earthquake scenario omits the delayed slump. '
};
const names={standard:'Point-source model',component:'Single shock',point:'Earthquake only',depth:'Ocean depth only'};
const mask=['','Grid land','Outside projection','No common data','Mixed or coastal cell',
  'Disconnected water','Beyond 30 hours','Grid disagreement above 60 min'];
const fmt=t=>[Math.floor(t/3600),Math.floor(t/60)%60,t%60].map(n=>String(n).padStart(2,'0')).join(':');
const coord=(x,y)=>Math.abs(y).toFixed(2)+(y<0?'° S':'° N')+' · '+Math.abs(x).toFixed(2)+(x<0?'° W':'° E');
const signed=(n,unit)=>(n>0?'+':'')+n+' '+unit;
let events=[],locationGrid,active,layer='a',data,timer,request=0,selection;
const travel=['#fbe48c','#73ebc7','#1cabc0','#26639c','#503d86'];
const contrast=['#41bed5','#1b374d','#ff965f'];
const deep=['#84edcb','#297ba4','#112b62'];
function ramp(colors,steps){
  const rgb=colors.map(c=>[1,3,5].map(k=>parseInt(c.slice(k,k+2),16)));
  return Array.from({length:steps+1},(_,i)=>{
    const z=i/steps*(rgb.length-1),k=Math.min(rgb.length-2,Math.floor(z));
    return rgb[k].map((v,j)=>Math.round(v+(rgb[k+1][j]-v)*(z-k)));
  });
}
const timeColors=ramp(travel,180),gapColors=ramp(contrast,200),depthColors=ramp(deep,100);
function legend(){
  const gap=layer==='diff',depth=active.family==='depth';
  const limit=depth?'500 m':'30 min';
  const color=document.createElement('i'),dot=document.createElement('span');
  dot.className='pin';dot.textContent='◎ Epicenter';
  color.className=gap?'differenceRamp':depth?'depthRamp':'';
  el('legend').replaceChildren(dot,gap?'≤ −'+limit:depth?'0 m':'0 h',color,
      gap?'≥ +'+limit:depth?'≥ 7 km':'30 h',' · Sand = land · Gray = withheld');
  if(gap) el('legend').prepend(el('b').textContent+' − '+el('a').textContent+(depth?'':' (rounded seconds)')+' · ');
}
function read(){
  const out=el('readout');
  if(!selection || !data) {
    out.textContent='Select the ocean or use arrow keys to compare a location.';
    return;
  }
  const {x,y}=selection, i=y*canvas.width+x,n=canvas.width*canvas.height;
  const point=data.depth?coord(active.west+(x+.5)/30,active.north-(y+.5)/30):
    coord(locationGrid[i]/100,locationGrid[i+n]/100);
  if(data.state[i]){
    out.textContent=(data.state[i]===2?'':point+'   ·   ')+mask[data.state[i]];
    return;
  }
  const a=data.a[i],b=data.b[i];
  const display=v=>data.depth?v+' m':fmt(v);
  const delta=data.depth?signed(b-a,'m'):signed(b-a,'s from rounded times');
  out.textContent=[point,el('a').textContent+' '+display(a),el('b').textContent+' '+display(b),delta].join('   /   ');
}
function draw(){
  if(!data)return;
  const w=canvas.width,h=canvas.height,{a,b,state,depth}=data;
  const pixels=ctx.createImageData(w,h),limit=Number(clock.value)*600;
  el('time').value=Math.floor(limit/3600)+' h '+String((limit/60)%60).padStart(2,'0')+' m';
  clock.setAttribute('aria-valuetext',el('time').value);
  for(let i=0;i<state.length;i++){
    if(state[i]===2)continue;
    const v=layer==='a'?a[i]:b[i];
    let c;
    if(state[i]) c=state[i]===1?[206,200,177]:[82,97,111];
    else if(layer==='diff'){
      const z=(b[i]-a[i])/(depth?500:1800);
      c=gapColors[Math.round(100+100*Math.max(-1,Math.min(1,z)))];
    } else if(depth)c=depthColors[Math.min(100,Math.round(v/70))];
    else c=v>limit?[13,44,64]:limit-v<600?[242,254,238]:timeColors[Math.floor(v/600)];
    const j=i*4;
    pixels.data[j]=c[0];pixels.data[j+1]=c[1];pixels.data[j+2]=c[2];pixels.data[j+3]=255;
  }
  ctx.putImageData(pixels,0,0);
  const scale=w/Math.max(1,canvas.clientWidth);
  function circle(x,y,r,stroke,fill){
    ctx.beginPath();ctx.arc(x,y,r*scale,0,Math.PI*2);ctx.fillStyle=fill;ctx.fill();
    ctx.lineWidth=2*scale;ctx.strokeStyle=stroke;ctx.stroke();
  }
  circle(active.x,active.y,8,'#142235','#ffc65d');
  circle(active.x,active.y,4,'#fff6db','#172536');
  if(selection)circle(selection.x+.5,selection.y+.5,5,'#ffffff','#131e29');
  read();
}
function pause(){
  clearInterval(timer);timer=null;el('play').textContent='▶ Play';
}
function show(next){
  pause();layer=next;
  for(const k of ['a','b','diff'])el(k).setAttribute('aria-pressed',String(k===next));
  el('player').hidden=active.family==='depth'||next==='diff';
  legend();draw();
}
function decode(buf,depth){
  const n=canvas.width*canvas.height;
  if(buf.byteLength!==n*(depth?5:9))throw Error('Size mismatch');
  const bytes=new Uint8Array(buf),view=new DataView(buf);
  function plane(offset){
    const values=new Uint32Array(n);
    let current=0;
    for(let i=0;i<n;i++){
      const j=offset+i;
      if(depth)values[i]=view.getUint16(offset+i*2,true);
      else {
        const change=bytes[j]|(bytes[j+n]<<8)|(bytes[j+2*n]<<16)|(bytes[j+3*n]<<24);
        current+=change;
        values[i]=current;
      }
    }
    return values;
  }
  return {state:bytes.subarray(0,n),a:plane(n),b:plane(n*(depth?3:5)),depth};
}
async function fetchAsset(name){
  const res=await fetch('/'+name,{mode:'same-origin',redirect:'error'});
  if(!res.ok)throw Error('Unavailable');
  return res;
}
async function load(){
  const version=++request;
  const kind=mode.value,depth=kind==='depth';
  pause();data=null;selection=null;zoom(false);read();
  canvas.width=depth?600:860;canvas.height=depth?420:425;
  canvas.classList.toggle('depth',depth);
  const status=el('loading');
  status.hidden=false;status.textContent='Loading map…';
  el('a').textContent=labels[kind][1];el('b').textContent=labels[kind][2];
  el('note').textContent=(scope[active.id]||'')+labels[kind][3];
  el('projection').textContent=depth?'Geographic grid · north up':'Equal Earth · centered at 160° W';
  show('a');
  history.replaceState(null,'','?event='+active.id+'&mode='+kind);
  try{
    const bytes=await (await fetchAsset(active.id+'.'+kind+'.bin')).arrayBuffer();
    if(version!==request)return;
    data=decode(bytes,depth);draw();status.hidden=true;
  } catch{
    if(version===request){data=null;status.textContent='Map unavailable. Reload to retry.';}
  }
}
function choose(e,kind){
  active=e;
  el('title').textContent=e.label;
  document.title=e.label+' · '+e.utc.slice(0,10)+' | Pacific Tsunami Atlas';
  el('origin').textContent=e.utc.slice(0,-1).replace('T',' ')+' UTC ↗';
  el('origin').href='https://earthquake.usgs.gov/earthquakes/eventpage/'+e.id;
  el('category').textContent=names[e.family].toUpperCase();
  mobile.value=e.id;
  for(const btn of list.children)btn.setAttribute('aria-current',String(btn.value===e.id));
  mode.replaceChildren(...e.modes.map(k=>new Option(labels[k][0],k)));
  if(e.modes.includes(kind))mode.value=kind;
  mode.disabled=e.modes.length===1;
  load();
}
function filter(){
  const normal=s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
  const q=normal(el('search').value.trim());
  const items=events.filter(e=>normal([e.label,e.utc.slice(0,10),e.id,names[e.family]].join(' ')).includes(q));
  el('count').textContent=items.length;
  list.replaceChildren(...items.map(e=>{
    const button=document.createElement('button'),line=document.createElement('span');
    button.value=e.id;line.textContent=e.utc.slice(0,10)+'  ·  '+names[e.family];
    button.append(e.label,line);button.setAttribute('aria-current',String(active===e));
    button.onclick=()=>choose(e,mode.value);return button;
  }));
  list.scrollTop=0;
  if(!items.length)list.textContent='No matching earthquakes.';
}
el('about').onclick=()=>document.querySelector('dialog').showModal();
el('search').oninput=filter;
mobile.onchange=()=>choose(events.find(e=>e.id===mobile.value),mode.value);
mode.onchange=load;
for(const v of ['a','b','diff'])el(v).onclick=()=>{if(active)show(v)};
clock.oninput=()=>{pause();draw()};
el('play').onclick=()=>{
  if(timer)return pause();
  if(!data)return;
  if(+clock.value>=180)clock.value=0;
  el('play').textContent='Ⅱ Pause';
  timer=setInterval(()=>{
    clock.value=Number(clock.value)+1;draw();
    if(+clock.value===180)pause();
  },150);
};
canvas.onclick=e=>{
  const r=canvas.getBoundingClientRect();
  selection={x:Math.min(canvas.width-1,Math.max(0,Math.floor((e.clientX-r.left)*canvas.width/r.width))),
             y:Math.min(canvas.height-1,Math.max(0,Math.floor((e.clientY-r.top)*canvas.height/r.height)))};
  draw();
};
canvas.onkeydown=e=>{
  if(!e.key.startsWith('Arrow'))return;
  e.preventDefault();
  selection??={x:canvas.width>>1,y:canvas.height>>1};
  const step=e.shiftKey?10:1;
  selection.x=Math.max(0,Math.min(canvas.width-1,selection.x+step*((e.key==='ArrowRight')-(e.key==='ArrowLeft'))));
  selection.y=Math.max(0,Math.min(canvas.height-1,selection.y+step*((e.key==='ArrowDown')-(e.key==='ArrowUp'))));
  if(viewport.classList.contains('closeup'))zoom(true);else draw();
};
window.onresize=draw;
document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()});
try{
  events=await (await fetchAsset('events.json')).json();
  const raw=await (await fetchAsset('coordinates.bin')).arrayBuffer();
  if(raw.byteLength!==860*425*4)throw Error('Missing coordinates');
  locationGrid=new Int16Array(raw);
  filter();
  mobile.replaceChildren(...events.map(e=>new Option(e.utc.slice(0,10)+' · '+e.label+(e.family==='depth'?' · depth only':''),e.id)));
  const params=new URLSearchParams(location.search);
  choose(events.find(e=>e.id===params.get('event'))||events.find(e=>e.id==='official20110311054624120_30'),params.get('mode'));
  const current=list.querySelector('[aria-current=true]');
  if(current) list.scrollTop=current.offsetTop-list.offsetTop-8;
}catch{el('loading').textContent='Catalog unavailable. Reload to retry.'}
