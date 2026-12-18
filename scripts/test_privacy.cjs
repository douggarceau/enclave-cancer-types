const fs=require("fs"),vm=require("vm"),assert=require("assert");
const handlers={},cache=new Map(),origin="https://enclavecancer.com";
const opened=new Map();const state={online:true};const notices=[];
const caches={async keys(){return [...opened.keys()]},async delete(k){opened.delete(k)},async open(key){if (!opened.has(key)){
  const values=new Map();
  opened.set(key,{values,async put(k,r){values.set(k,r)},async keys(){return [...values.keys()]},async delete(k){values.delete(k)},async match(k){return values.get(k)?.clone()}});
}return opened.get(key)}};
const context={self:{addEventListener(n,f){handlers[n]=f},location:{origin},skipWaiting(){},clients:{claim(){},async get(){return {postMessage(x){notices.push(x)}}}}},caches,URL,Request,Response,Headers,fetch:async target=>{
 if(!state.online)throw Error('offline');
 let u=new URL(target.url||target,origin);if(u.pathname.startsWith("/feeds/"))return new Response('{"ok":true}');
 assert(fs.existsSync('./'+u.pathname.slice(1))||u.pathname.startsWith('/img/'),u.pathname);
 return new Response(u.pathname.endsWith("html")?'<div id="enclaveStatus" hidden></div>':"js")
}};
vm.createContext(context);vm.runInContext(fs.readFileSync("sw.js","utf8"),context);
async function request(u){let r,w;handlers.fetch({request:new Request(origin+u),clientId:'123',respondWith(p){r=p},waitUntil(p){w=p}});await w;return r}
async function life(event){let wait;handlers[event]({waitUntil(p){wait=p}});await wait}
(async()=>{
 await caches.open("enclave-v1");await caches.open("another-project");
 await life("install");await life("activate");
 assert(!opened.has("enclave-v1")&&opened.has("another-project"));
 assert((await request("/type.html?t=foo")).ok);
 assert(!(await request("/feeds/cancer.json?q=123")));
 for(let i=0;i<103;i++)await request("/feeds/item-"+i+".json");
 let entries=[...opened.values()].flatMap(v=>[...v.values.keys()]);
 assert(!entries.some(k=>k.includes("?")));assert(entries.filter(k=>k.startsWith("/feeds/")).length===96);
 assert((await request("/diagnosis-small-cell-lung-cancer.html")).ok);
 state.online=false;
 assert((await request("/diagnosis-small-cell-lung-cancer.html#patient")).ok);
 for (let u of ["/","/index.html?q=foo","/type.html?t=dummy"]){let res=await request(u);assert(res.ok);let s=await res.text();assert(s.includes("enclaveStatus"));assert(!s.includes("foo"));}
 assert((await request("/feeds/item-100.json")).ok);
 assert(notices.at(-1).at>0);assert(!(await request("/feeds/missing.json")).ok);
 for(const v of opened.values()) for(const res of v.values.values())res.headers.set("X-Enclave-Downloaded","1");
 assert(!(await request("/feeds/item-100.json")).ok); assert(!(await request("/")).ok);
 console.log("SW checks passed");
})().catch(e=>{console.log(e);process.exitCode=1})
