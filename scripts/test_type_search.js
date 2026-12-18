"use strict";
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
require('../type-search.js');
const directory=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/types.json'),'utf8'));
const home=fs.readFileSync(path.join(__dirname,'../index.html'),'utf8');
const rows=JSON.parse(home.match(/const ROWS = (\[.*\]);/)[1]);
const rowId=t=>t.k||t.u.replace(/^.*[?&]t=|^.*?diagnosis-/,"").split(/[?#]/)[0].replace(/\.html$/,"");
const syntheticRows=pattern=>rows.map(t=>({...t,k:undefined,u:pattern(rowId(t))}));
for(const list of [directory,rows,syntheticRows(id=>"type.html?t="+id),syntheticRows(id=>"diagnosis-"+id+".html#patient"),syntheticRows(id=>id)]) {
  const search=q=>list.filter(t=>enclaveTypeMatches(t,q)).map(rowId).sort();
  assert.equal(search('').length,directory.length);
  for(const t of list)assert.ok(enclaveTypeMatches(t,t.n),t.n);
  assert.equal(search('AT/RT').length,1);
  assert.deepEqual(search('AT/RT'),search('ATRT'));
  assert.deepEqual(search('DIPG'),['childhood-diffuse-intrinsic-pontine-glioma']);
  assert.deepEqual(search('GBM'),['childhood-glioblastoma-multiforme']);
  assert.equal(search('ALL').length,3);
  assert.ok(search('ALL').every(k=>k.endsWith('leukemia-all')));
  assert.deepEqual(search('small cell lung cancer'),['small-cell-lung-cancer']);
  assert.deepEqual(search('non-small cell lung cancer'),['non-small-cell-lung-cancer']);
  assert.equal(search('hodgkin lymphoma').length,2);
  assert.equal(search('non-hodgkin lymphoma').length,3);
  assert.equal(search('brain cancer').length,25);
  assert.equal(search('pediatric neuro-oncology').length,24);
  assert.equal(search('pediatric').length,89);
  assert.equal(search('paediatric medulloblastoma').length,1);
  assert.equal(search('glioma').includes('childhood-pheochromocytoma-and-paraganglioma-tumors'),false);
  assert.equal(search('zzzxxx').length,0);
  const required={
    "bowel":["colon-cancer","rectal-cancer"],
    "uterine":["endometrial-cancer"],"uterus":["endometrial-cancer"],
    "pancreas":["pancreatic-cancer","childhood-pancreatic-tumors"],
    "esophagus":["esophageal-cancer"],
    "bile duct":["biliary-cancer","intrahepatic-cholangiocarcinoma-icc"],
    "ovary":["ovarian-cancer","childhood-ovarian-tumors"],
    "cervix":["cervical-cancer"],"testicle":["testicular-cancer","childhood-testicular-tumors"],
    "larynx":["throat-laryngeal-cancer"],
    "eye":["childhood-retinoblastoma"],
    "head and neck":["mouth-oral-cavity-cancer","throat-laryngeal-cancer","salivary-gland-cancer","childhood-nasopharyngeal-carcinoma"],
    "blood cancer":["acute-myeloid-leukemia-aml","hodgkin-lymphoma","multiple-myeloma"],
    "hodgkins":["hodgkin-lymphoma","childhood-hodgkin-lymphoma"],
    "ewings":["ewing-sarcoma","childhood-ewing-sarcoma"],
    "breat":["breast-cancer"],
    "liver":["liver-cancer","hepatocellular-carcinoma-hcc","childhood-hepatocellular-carcinoma","childhood-hepatoblastoma","intrahepatic-cholangiocarcinoma-icc"],
    "kidney":["kidney-cancer","childhood-wilms-tumor"],
    "skin":["skin-cancer","melanoma","childhood-melanoma","merkel-cell-carcinoma"]
  };
  for(const [query,ids] of Object.entries(required)){
    const matches=search(query);
    for(const id of ids)assert.ok(matches.includes(id),query+" must include "+id);
  }
  assert.deepEqual(search("hodgkins"),search("Hodgkin’s"));
  assert.deepEqual(search("non-hodgkins lymphoma"),search("NHL"));
  assert.equal(search("hodgkins").length,2);
  assert.equal(search("blood cancer").includes("sickle-cell-disease"),false);
  assert.equal(search("blood cancer").includes("childhood-white-blood-cell-disorders"),false);
  assert.deepEqual(search("head & neck"),search("head and neck"));
  assert.deepEqual(search("breat"),["breast-cancer"]);
  const shortcut=q=>enclaveTrialHref(q,list.filter(t=>enclaveTypeMatches(t,q)));
  assert.equal(shortcut("DIPG"),"");
  assert.equal(shortcut("trials"),"finder.html");
  assert.equal(shortcut("Find a clinical trial"),"finder.html");
  assert.equal(shortcut("clinical trials for breast cancer"),"finder.html?t=breast-cancer");
  assert.equal(shortcut("breast cancer trials near 12345"),"finder.html");
  assert.equal(shortcut("small cell lung cancer trials"),"finder.html?t=small-cell-lung-cancer");
  assert.equal(shortcut("kidney trials"),"finder.html");

}
console.log("Directory checks passed",rows.length,"homepage and",directory.length,"patient names");
const vm=require('node:vm');
const read=file=>fs.readFileSync(path.join(__dirname,"..",file),'utf8');
// Exercise each actual results template. Trial-only queries should never render an empty state.
const patientTemplate=read("patients.html");
function renderDirectory(query,patient=false) {
  const elements={};
  const element=id=>elements[id]||(elements[id]={value:""});
  const context={
    window:{enclaveTypeMatches,enclaveTrialHref},document:{getElementById:element},
    TY:directory,PI:{},shown:30,$:element,norm:t=>t.toLowerCase(),esc:String,query
  };
  element("pq").value=query;
  const code=patient?patientTemplate.slice(patientTemplate.indexOf('function draw(){const q=norm($("pq")'),patientTemplate.indexOf('$("pq").addEventListener'))+"\ndraw();":
    home.slice(home.indexOf("const ROWS = "),home.indexOf("function go(){ st.shown"))+"\nst.q=query;render();";
  vm.runInNewContext(code,context);
  return [element(patient?"pcount":"count").textContent,element(patient?"plist":"list").innerHTML];
}
for(const patient of [false,true]){
  const [count,links]=renderDirectory("trials",patient);
  assert.equal(count,"1 result");
  assert.match(links,/href="finder\.html"/);
  assert.doesNotMatch(links,/No cancer types match/);
  assert.match(renderDirectory("clinical trials for DIPG",patient)[1],/href="finder\.html\?t=childhood-diffuse-intrinsic-pontine-glioma"/);
  assert.match(renderDirectory("breat",patient)[1],/Breast Cancer/);
  assert.match(renderDirectory("zzzxxx",patient)[1],/No cancer types match/);
}
console.log("Trial Finder, common searches, aliases and both directory renderers passed");
const directoryData=JSON.parse(read("data/directory.json"));
const centers=read("centers.html");
const vals={cshow:{value:"ped"},cnote:{},ccount:{},clist:{},cmore:{}};
const ctx={HERE:null,$:id=>vals[id],esc:String,shareBtn:()=>"",directoryData};
vm.runInNewContext(centers.slice(centers.indexOf("let ALL=[],shown="),centers.indexOf('$("lform").innerHTML'))+
'\nALL=directoryData.centers.map(c=>({...c,us:true})).concat(directoryData.intl);shown=200;draw()',ctx);
assert.ok(vals.clist.innerHTML.includes("Dana-Farber"));
assert.ok(vals.clist.innerHTML.includes("/pediatric-outpatient-care"));
assert.equal(vals.ccount.textContent,"24 of 24 centers");
assert.ok(!vals.clist.innerHTML.includes("tel:"));
vals.cshow.value="research"; vm.runInNewContext('draw()',ctx);
assert.equal(vals.ccount.textContent,"8 of 8 centers");
vals.cshow.value="care";vm.runInNewContext('draw()',ctx);
assert.equal(vals.ccount.textContent,"66 of 66 centers");
assert.ok(directoryData.centers.every(c=>c.phone&&!c.url.endsWith('/find')));
const conf=read('conferences.html');
const asco=JSON.parse(read("data/conferences.json")).find(c=>c.n==="ASCO Annual Meeting 2027");
const timeCtx={asco};
const due=vm.runInNewContext(conf.slice(conf.indexOf("function easternDeadline"),conf.indexOf("function addToCalendar"))+
'\nasco.dl.map(d=>new Date(easternDeadline(d.d,d.time)).toISOString())',timeCtx);
assert.equal(due[0],"2027-01-27T04:59:00.000Z");
assert.equal(due[1],"2027-03-08T17:00:00.000Z");
console.log('Center filters and Eastern time ASCO deadlines passed');
