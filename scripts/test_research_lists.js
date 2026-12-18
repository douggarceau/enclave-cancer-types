"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
global.window = global;
require("../research-lists.js");
const R = window.EnclaveResearch;
const types = require("../data/types.json");
const byID = k => types.find(t=>t.k===k);
const h = byID("childhood-hodgkin-lymphoma");
const lung = byID("small-cell-lung-cancer");
assert.equal(R.fiscal(new Date("2026-10-01T03:59:59Z")),2026);
assert.equal(R.fiscal(new Date("2026-10-01T04:00:00Z")),2027);
assert(R.validORCID("0000-0002-1825-0097"));
assert(!R.validORCID("0000-0002-1825-0099"));
assert(!R.validORCID("0000-0002-1825-009"));
assert(!R.grant(h,{title:"Childhood non-Hodgkin lymphoma"}));
assert(!R.grant(h,{title:"Hodgkin lymphoma in adults"}));
assert(R.grant(h,{title:"Paediatric Hodgkin lymphoma"}));
assert(!R.grant(lung,{title:"Non-small cell lung cancer"}));
assert(R.grant(lung,{title:"Small-cell lung cancer research"}));
const test = [
  ["Bad","Childhood non-Hodgkin lymphoma",700,2027],
  ["Age","Hodgkin lymphoma in older adults",700,2027],
  ["Old","Pediatric Hodgkin lymphoma",300,2025],
  ["1R01CA1-01","Childhood Hodgkin lymphoma",100,2026],
  ["5R01CA1-02","Childhood Hodgkin lymphoma",50,2027],
  ["1R01CA2-01","Pediatric Hodgkin lymphoma",90,2026]
].map(([num,title,amount,fy],i)=>({num,title,amount,fy,id:String(i)}));
assert.deepEqual(R.projects(h,{type:h.n,items:test},2027).map(p=>p.amount),[90,50]);
assert.equal(R.projects(h,{type:lung.n,items:test},2027).length,0);
const stats={topics:0,projects:0,fundedTopics:0,authors:0,authorTopics:0};
for(const t of types){
  const read=which=>JSON.parse(fs.readFileSync(path.join(__dirname,"..","feeds",which,t.k+".json")));
  const f=read("funded"),e=read("experts");
  assert.equal(t.n,f.type);
  assert.equal(t.n,e.type);
  const p=R.projects(t,f),a=R.authors(t,e);
  assert(p.length<=25);
  assert(p.every((v,i)=>!i || (+v.amount||0)<=(+p[i-1].amount||0)));
  assert(p.every(v=>+v.fy>=R.fiscal()-1 && +v.fy<=R.fiscal()));
  if(R.childTopic(t))assert(p.every(v=>R.child.test(v.title)||v.pediatricAbstract===true));
  assert(a.every(v=>!v.orcid||R.validORCID(v.orcid)));
  stats.topics++;stats.projects+=p.length;stats.authors+=a.length;
  if(p.length) stats.fundedTopics++;
  if(a.length) stats.authorTopics++;
}
console.log("Research lists passed",stats);
