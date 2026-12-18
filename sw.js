// Offline copies of public resources only. Bump VERSION when the app shell changes.
const VERSION = "v4-20261218";
const SHELL = "enclave-shell-" + VERSION, PUBLIC = "enclave-public-" + VERSION;
const CORE = new Set(("index type news grants conferences patients clinicians mylist feedback privacy finder centers drugs fda funded experts")
  .split(" ").map(n => "/" + n + ".html").concat(["/data/types.json","/manifest.webmanifest","/img/app-icon-192.png","/research-lists.js","/type-search.js","/navigation.js","/navigation.css","/diagnosis-pages.css","/diagnosis-pages.js"]));
const DAY = 86400000, MAX = 96, SAVED = "X-Enclave-Downloaded";
function stamp(response) {
  const headers = new Headers(response.headers);
  headers.set(SAVED, String(Date.now()));
  headers.delete("content-encoding");
  headers.delete("content-length");
  return new Response(response.body, {headers});
}
async function install() {
  const cache = await caches.open(SHELL);
  await Promise.all([...CORE].map(async path => {
    const res = await fetch(path,{cache:"reload",referrerPolicy:"no-referrer"});
    if (res.status !== 200 || res.redirected) throw Error("App shell unavailable");
    await cache.put(path,stamp(res));
  }));
  await self.skipWaiting();
}
self.addEventListener("install", e => e.waitUntil(install()));
self.addEventListener("activate", e => e.waitUntil((async()=>{
  for (const key of await caches.keys()) {
    if(key.startsWith("enclave-") && key!==SHELL && key!==PUBLIC) await caches.delete(key);
  }
  await self.clients.claim();
})()));
function keyFor(req){
  if(req.method!=="GET" || req.headers.has("Range")) return;
  const u = new URL(req.url);
  if(u.origin !== self.location.origin) return;
  const path = u.pathname==="/" ? "/index.html" : u.pathname;
  // HTML query strings are client-side state. Only canonical HTML enters storage.
  if(CORE.has(path)) return path;
  if(/^\/diagnosis-[a-z0-9-]+\.html$/.test(path)) return path;
  if(u.search || !/^\/(?:hero\.jpg|img\/[\w-]+\.(?:png|jpg|webp)|(?:data|feeds)\/(?:[a-z-]+\/)?[\w-]+\.json)$/.test(path)) return;
  return path;
}
async function save(path,res) {
  const name=CORE.has(path)?SHELL:PUBLIC, cache=await caches.open(name);
  await cache.put(path,stamp(res));
  if(name===PUBLIC){
    const keys=await cache.keys();
    for(const old of keys.slice(0,Math.max(0,keys.length-MAX)))await cache.delete(old);
  }
}
async function fallback(e,path) {
  const html=path.endsWith(".html"), cache=await caches.open(CORE.has(path)?SHELL:PUBLIC);
  let copy=await cache.match(path);
  let at=Number(copy?.headers.get(SAVED));
  const limit=path.endsWith(".json")?DAY:14*DAY;
  if(copy && (!at||Date.now()-at>limit||at>Date.now()+60000)){
    await cache.delete(path);copy=null;at=0;
  }
  if(html){
    if(!copy)return new Response('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Enclave offline</title><main><h1>Enclave is offline</h1><p>Reconnect and refresh to open this page.</p></main></html>',{status:503,headers:{"Content-Type":"text/html;charset=utf-8"}});
    const body=(await copy.text()).replace('<div id="enclaveStatus"', '<div id="enclaveStatus" data-download="'+at+'"');
    return new Response(body,{headers:copy.headers});
  }
  if(e.clientId&&path.endsWith(".json")){
    const client=await self.clients.get(e.clientId);
    if(client) client.postMessage({kind:"enclave-offline",at});
  }
  return copy || new Response("",{status:503,statusText:"Unavailable offline"});
}
self.addEventListener("fetch",e=>{
  const path=keyFor(e.request);
  if(!path)return;
  let writing=Promise.resolve();
  const result=fetch(e.request).then(res=>{
    if(res.status===200&&!res.redirected&&!/no-store|private/i.test(res.headers.get("cache-control")||"")&&!new URL(e.request.url).search){
      writing=save(path,res.clone()).catch(()=>{});
    }
    return res;
  },()=>fallback(e,path));
  e.respondWith(result);
  e.waitUntil(result.then(()=>writing,()=>{}));
});
