# Keep exact TypeScript and HTML template lines for the pinned build.
# ruff: noqa: E501
import hashlib
from pathlib import Path

root = Path(__file__).resolve().parent
path = root.parent / "local-only" / "stations.index"
digest = hashlib.sha256(path.read_bytes()).hexdigest()
assert digest == "c0fe55cda144195951ae51e178fce4d713566dd65381ce6f76d60bb2e3b8553e"
s = (
    (root / "server.mjs")
    .read_text()
    .replace("new URL('public/", "new URL('../package/public/")
    .replace("new URL('checksums", "new URL('../package/checksums")
)
s = s.replace(
    "assets.set('/',",
    """const folder=new URL('../local-only/', import.meta.url);
const port=Number(process.env.PORT||4400);
const add=(file,pin)=>{
 if(!/^(stations\\.index|[a-z0-9_]+-[0-9]{7}\\.trace)$/.test(file))throw Error("Unexpected filename");
 const url=new URL(file,folder);
 if(!lstatSync(url).isFile())throw Error("Unexpected asset");
 const raw=readFileSync(url);
 if(createHash('sha256').update(raw).digest('hex')!==pin)throw Error('Unverified local data');
 assets.set('/'+file,{raw,type:'application/octet-stream'});return raw;
};
const digest="DIGEST";
const data=add("stations.index",digest);
for(const b of Object.values(JSON.parse(data)))for(const f of Object.values(b.files))add(f.file,f.sha256);
const page=assets.get('/demos.html');
page.raw=Buffer.from(page.raw.toString().replace('<head>',`<head><meta name="station-review" data-size="${data.length}" content="${digest}">`).replace('<title>','<title>Local station review · '));
page.packed=gzipSync(page.raw);
const credits=assets.get('/credits.html');
credits.raw=Buffer.from(credits.raw.toString().replace('Station records, reported times','Published arrival reports').replace('<h2>49 locations','<h2>Local station review</h2><p>NOAA CO-OPS, 233 station records. One-minute measurements are preliminary. Six-minute measurements carry verified quality flags. Station datums are local. These are descriptive water levels, with missing values left blank. No arrival times are inferred. Keep this edition local. <a href="https://tidesandcurrents.noaa.gov/disclaimers.html">NOAA cautions</a></p><h2>49 locations'));
credits.packed=gzipSync(credits.raw);
assets.set('/', """.replace("DIGEST", digest),
)
s = (
    s.replace(
        "  const path=req.url",
        """  if(req.headers.host!=='127.0.0.1:'+port||req.headers['sec-fetch-site']==='cross-site'&&req.headers['sec-fetch-mode']!=='navigate')return res.writeHead(403).end();
  res.setHeader('Cross-Origin-Resource-Policy','same-origin');
  const path=req.url""",
    )
    .replace("'no-cache'", "'no-store'")
    .replace("process.env.HOST||'127.0.0.1'", "'127.0.0.1'")
    .replace("Number(process.env.PORT||8080)", "port")
)
(root / "local.mjs").write_text(s)
