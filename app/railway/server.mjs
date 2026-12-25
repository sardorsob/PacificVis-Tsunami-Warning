import { createHash } from 'node:crypto';
import { lstatSync, readFileSync, readdirSync } from 'node:fs';
import { createServer } from 'node:http';
import { gunzipSync } from 'node:zlib';

const root = new URL('./public/', import.meta.url);
const manifest = JSON.parse(readFileSync(new URL('./checksums.json', import.meta.url)));
const types = { html:'text/html; charset=utf-8', css:'text/css', js:'text/javascript',
  json:'application/json', bin:'application/octet-stream' };
const assets = new Map();
if (Object.keys(manifest).length !== 216 || !lstatSync(root).isDirectory() || readdirSync(root).length !== 216)
  throw Error('Unexpected public directory');
for (const name of readdirSync(root)) {
  const file = new URL(name, root);
  if (!/^(index\.html|atlas\.(js|css)|events\.json|coordinates\.bin|[a-z0-9_]+\.(scale|source|product|bathymetry|fine|point|coastal|depth)\.bin)$/.test(name)
      || !lstatSync(file).isFile()) throw Error('Unexpected asset');
  const bytes = readFileSync(file);
  if (createHash('sha256').update(bytes).digest('hex') !== manifest[name])
    throw Error('Asset integrity failure');
  assets.set('/'+name, { bytes, type:types[name.split('.').pop()] });
}
assets.set('/', assets.get('/index.html'));
assets.set('/health', {bytes: Buffer.from('ok'), type:'text/plain'});
const host = process.env.HOST || '127.0.0.1';
const server = createServer((req,res)=>{
  const path = req.url.split('?')[0];
  const asset = assets.get(path);
  res.setHeader('X-Content-Type-Options','nosniff');
  res.setHeader('Referrer-Policy','no-referrer');
  res.setHeader('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'");
  if (!['GET','HEAD'].includes(req.method)) return res.writeHead(405, {Allow:'GET, HEAD'}).end();
  if (!asset) return res.writeHead(404).end();
  let {bytes,type} = asset;
  if (path.endsWith('.bin')) {
    res.setHeader('Vary','Accept-Encoding');
    if (/(^|,)\s*gzip\s*(,|$)/i.test(req.headers['accept-encoding'] || ''))
      res.setHeader('Content-Encoding','gzip');
    else bytes = gunzipSync(bytes);
  }
  res.writeHead(200, {'Content-Type':type,'Content-Length':bytes.length,
    'Cache-Control':path.endsWith('.bin') ? 'public, max-age=3600' : 'no-cache'});
  res.end(req.method === 'HEAD' ? undefined : bytes);
});
server.listen(Number(process.env.PORT || 8080),host,()=>console.log('Atlas ready',server.address().port));
