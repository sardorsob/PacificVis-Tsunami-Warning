import { createHash } from 'node:crypto';
import { lstatSync, readFileSync, readdirSync } from 'node:fs';
import { createServer } from 'node:http';
import { gzipSync,gunzipSync } from 'node:zlib';
const root=new URL('public/',import.meta.url);
const manifest=JSON.parse(readFileSync(new URL('checksums.json',import.meta.url)));
const types={html:'text/html; charset=utf-8',js:'text/javascript; charset=utf-8',css:'text/css; charset=utf-8',png:'image/png',webp:'image/webp',bin:'application/octet-stream'};
const assets=new Map();
if(!lstatSync(root).isDirectory() || readdirSync(root).length!==219 || Object.keys(manifest).length!==219)throw Error('Unexpected public inventory');
for(const name of readdirSync(root)){
  const url=new URL(name,root);
  if(!/^(?:demos\.html|credits\.html|atlas-card\.png|(?:demos|land-50m|borders-50m|relief)-[a-zA-Z0-9_-]+\.(?:js|css|webp)|[a-z0-9_]+\.(?:product|source|scale|bathymetry|coastal|fine|point|depth)\.bin)$/.test(name)||!lstatSync(url).isFile())throw Error("Unexpected asset");
  const buf=readFileSync(url),ext=name.split('.').pop();
  if(createHash('sha256').update(buf).digest('hex')!==manifest[name])throw Error("Asset integrity failure");
  const packed=ext==='bin'?buf:(ext==='webp'||ext==='png')?null:gzipSync(buf);
  assets.set('/'+name,{raw:ext==='bin'?null:buf,packed,type:types[ext]});
}
assets.set('/',assets.get('/demos.html'));
assets.set('/health',{raw:Buffer.from('ok'),type:'text/plain'});
const server=createServer((req,res)=>{
  const path=req.url.split('?')[0],item=assets.get(path);
  res.setHeader('X-Content-Type-Options','nosniff');
  res.setHeader('Referrer-Policy','no-referrer');
  res.setHeader('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'");
  if(!['GET','HEAD'].includes(req.method))return res.writeHead(405,{Allow:'GET, HEAD'}).end();
  if(!item)return res.writeHead(404).end();
  const gzip=item.packed && /(?:^|,)\s*gzip\s*(?:,|$)/i.test(req.headers['accept-encoding']||'');
  const body=gzip?item.packed:item.raw??gunzipSync(item.packed);
  if(gzip)res.setHeader('Content-Encoding','gzip');
  res.writeHead(200,{'Vary':'Accept-Encoding','Content-Type':item.type,'Content-Length':body.length,'Cache-Control':'no-cache'});
  res.end(req.method==='HEAD'?undefined:body);
});
server.listen(Number(process.env.PORT||8080),process.env.HOST||'127.0.0.1',()=>console.log('Arcade ready',server.address().port));
