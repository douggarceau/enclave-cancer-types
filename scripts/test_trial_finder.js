// Run with node scripts/test_trial_finder.js. No live requests or personal data.
const fs=require('node:fs'), assert=require('node:assert/strict'), vm=require('node:vm');
const html=fs.readFileSync(__dirname+'/../finder.html','utf8');
const src=html.slice(html.indexOf('let HERE=null'),html.indexOf('\n}',html.indexOf('$("trialMore").addEventListener')));
const fields={}, $=id=>fields[id] ||= {value:"",hidden:false,addEventListener(){}};
const t={k:'pediatric-example',a:['pediatric'],q:['example']};
const topics=require('../data/types.json');
const topic=key=>topics.find(x=>x.k===key);
const small=topic('small-cell-lung-cancer'), h=topic('hodgkin-lymphoma'), ph=topic('childhood-hodgkin-lymphoma');
const all=topic('acute-lymphoblastic-leukemia-all'), plexus=topic('childhood-choroid-plexus-tumor');
const location={search:'?t=pediatric-example'};
const esc=String;
let page=0;
const trial={
  identificationModule:{nctId:"NCT00000001",briefTitle:"Example"},
  eligibilityModule:{minimumAge:"1 Month",maximumAge:"21 Years",stdAges:['CHILD','ADULT']},
  statusModule:{overallStatus:"RECRUITING"},
  contactsLocationsModule:{locations:[
    {facility:'Closed',status:'COMPLETED',geoPoint:{lat:0,lon:0}},
    {facility:'Unknown',geoPoint:{lat:0,lon:0}},
    {facility:'Too far',status:'RECRUITING',geoPoint:{lat:4,lon:4}},
    {facility:'Eligible',status:'RECRUITING',geoPoint:{lat:0,lon:0.4}}]}
};
const mock=async(url,options)=>{
  if(url==='data/types.json')return {json:async()=>[t,...topics]};
  const p=new URL(url).searchParams;
  assert.equal(p.get('aggFilters'),'ages:child');
  assert.equal(options.referrerPolicy,'no-referrer');
  assert.equal(options.credentials,'omit');
  assert.equal(p.get('filter.geo'),null);
  assert.equal(p.get('pageToken'),page?'next':null);
  page++;
  const result=structuredClone(trial);result.identificationModule.nctId='NCT0000000'+page;
  return {ok:true,json:async()=>({studies:[{protocolSection:result}],nextPageToken:page===1?'next':null})};
};
const ctx=vm.createContext({$,fetch:mock,location,esc,shareBtn:()=>'',saveBtn:()=>'',URLSearchParams,AbortController,setTimeout,clearTimeout});
vm.runInContext(src,ctx);
async function run(){
  await new Promise(done=>setImmediate(done));
  assert.equal($('fage').value,'child');
  const matches=(min,max=undefined,ages=['CHILD'],title='Study',nct='NCT00000001')=>ctx.ageMatches({minimumAge:min,maximumAge:max,stdAges:ages},'child',title,nct);
  assert(!matches('18 Years')); assert(!matches('216 Months')); assert(matches('215 Months'));
  assert(!matches('17 Years','16 Years')); assert(!matches('6 Years',null,['ADULT']));
  assert(!matches('unknown'));assert(!matches('1 Year',null,['CHILD'],'Adults with a tumor'));
  assert(!matches('1 Year',null,['CHILD'],'Study','NCT06198296'));
  assert(matches('3 Weeks','6 Months'));assert(matches('1 Year',null,['CHILD'],'Children and adults'));
  const pick=(p,radius,place={lat:0,lon:0})=>ctx.trialResult({protocolSection:p},{age:'child',place,radius});
  assert.equal(pick(trial,50).near.l.facility,'Eligible');
  assert.equal(pick(trial,20),null);
  assert.equal(pick(trial,0,null).near.m,null);
  assert.equal(pick(trial,0,null).sites,2);
  const stale=structuredClone(trial);stale.contactsLocationsModule.locations.length=2;
  assert.equal(pick(stale,100),null);assert.equal(pick(stale,0,null).near,null);
  stale.statusModule.overallStatus='ENROLLING_BY_INVITATION';assert.equal(pick(stale,0,null),null);
  await ctx.search();
  assert.match($('flist').innerHTML,/Listed recruiting site/);
  assert.doesNotMatch($('flist').innerHTML,/Nearest|Closed|Unknown/);
  assert.equal($('trialMore').hidden,false);
  await vm.runInContext("requestTrials(current)",ctx);
  assert.match($('fcount').textContent,/2 studies/);assert.equal($('trialMore').hidden,true);
  const check=(T,title,conditions=[],age='',el=trial.eligibilityModule)=>{
    const p={...trial,eligibilityModule:el,conditionsModule:{conditions},
      identificationModule:{nctId:'NCT00000001',briefTitle:title}};
    return ctx.trialResult({protocolSection:p},{age,T});
  };
  for(const type of topics){
    const url=new URL(ctx.ctgovLink(type,''));
    const condition=url.searchParams.get('cond');
    for(const term of type.q)assert(condition.includes('"'+term+'"'));
    for(const term of type.exclude||[])assert(condition.includes('"'+term+'"'));
    for(const rule of [...type.direct||[],...type.reject||[]])new RegExp(rule,"i");
  }
  for(const title of ["ALK-positive NSCLC","KRAS G12D NSCLC","Non–small-cell lung cancer","Nonsmall Cell Lung Cancer","Non-SCLC"]){
    assert.equal(check(small,title,["Small Cell Lung Cancer"]),null,title);
  }
  assert.equal(check(small,"Extensive stage SCLC",["Non-small cell lung cancer"]),null);
  assert(check(small,"Extensive stage SCLC"));
  assert(check(small,"Small-cell lung cancer"));
  assert.equal(check(small,"Solid tumors"),null);
  assert.equal(check(small,"Solid tumors",["Lung cancer","Small Cell Lung Cancer"]).condition,"Small Cell Lung Cancer");
  for(const T of [h,ph]){
    assert.equal(check(T,"CLL, SLL or NHL"),null);
    assert.equal(check(T,"Non‑Hodgkin lymphoma",["Hodgkin lymphoma"]),null);
    assert.equal(check(T,"Lymphoma",["Non Hodgkin's Lymphoma"]),null);
    assert(check(T,"Hodgkin lymphoma"));
  }
  assert(check(topic("non-hodgkin-lymphoma"),"Non-Hodgkin lymphoma"));
  assert(check(topic("non-small-cell-lung-cancer"),"ALK-positive NSCLC"));
  assert.equal(check(all,"Pediatric relapse in acute lymphoblastic leukemia"),null);
  assert.equal(check(all,"Acute lymphoblastic leukemia study",[],"",{stdAges:["CHILD"],maximumAge:"17 Years"}),null);
  assert.equal(check(all,"Acute lymphoblastic leukemia study",[],"",{stdAges:["ADULT"],maximumAge:"215 Months"}),null);
  assert.equal(check(all,"Acute lymphoblastic leukemia study",[],"",{}),null);
  assert(check(all,"Acute lymphoblastic leukemia study",[],"",{stdAges:["ADULT"],maximumAge:"216 Months"}));
  assert(check(all,"Acute lymphoblastic leukemia study",[],"",{stdAges:["OLDER_ADULT"],minimumAge:"72 Years"}));
  assert.equal(check(all,"Acute lymphoblastic leukemia study",[],"adult",{stdAges:["OLDER_ADULT"],minimumAge:"72 Years"}),null);
  assert(check(all,"Acute lymphoblastic leukemia study",[],"older_adult",{stdAges:["OLDER_ADULT"],minimumAge:"72 Years"}));
  assert(check(all,"Children and adults with acute lymphoblastic leukemia"));
  assert.equal(check(plexus,"Pediatric head injury",["Choroid plexus tumor"]),null);
  assert.equal(check(plexus,"Pediatric brain tumors",["Brain tumors"]),null);
  assert.equal(check(plexus,"Pediatric brain tumors",["Choroid plexus carcinoma"]).condition,"Choroid plexus carcinoma");
  assert.equal(check(topic("childhood-adrenal-tumors"),"Primary aldosteronism",["Adrenal tumor"]),null);
  assert.equal(check(topic("childhood-tectal-glioma"),"Pediatric low-grade glioma",["Glioma"]),null);
  assert(check(topic("childhood-tectal-glioma"),"Pediatric low-grade glioma",["Tectal plate glioma"]));
  $('ftype').value=small.k;ctx.selectTrialTopic();
  assert.equal($('fage').value,"");assert.equal($('ageChild').disabled,true);
  assert.equal($('adultNote').hidden,false);assert.equal($('childNote').hidden,true);
  let query;
  ctx.fetch=async url=>{
    query=new URL(url).searchParams;
    const p={...trial,conditionsModule:{conditions:["Small Cell Lung Cancer"]}};
    return {ok:true,json:async()=>({studies:[{protocolSection:p}]})};
  };
  await ctx.search();
  assert.match(query.get('fields'),/,Condition,/);
  assert.match(query.get('query.cond'),/\) AND NOT \(/);
  assert.match(query.get('query.cond'),/"NSCLC"/);
  assert.equal(query.get('aggFilters'),'ages:adult older');
  assert.match($('flist').innerHTML,/Registry condition: Small Cell Lung Cancer/);
  const external=new URL(ctx.ctgovLink(small,""));
  assert.equal(external.searchParams.get('cond'),query.get("query.cond"));
  assert.equal(external.searchParams.get('aggFilters'),'status:rec,ages:adult older');
  $('fage').value="older_adult";await ctx.search();
  assert.equal(query.get("aggFilters"),'ages:older');
  const retries=[];
  ctx.fetch=async url=>{
    const params=new URL(url).searchParams;
    retries.push(params);
    if(params.has("aggFilters"))return {status:400,ok:false};
    const p={...trial,conditionsModule:{conditions:["Small Cell Lung Cancer"]}};
    return {ok:true,json:async()=>({studies:[{protocolSection:p}],nextPageToken:'continue'})};
  };
  await ctx.search();
  assert.match($("fcount").textContent,/0 studies/);
  await vm.runInContext("requestTrials(current)",ctx);
  assert.equal(retries.at(-1).get('pageToken'),'continue');
  assert.equal(retries.at(-1).has('aggFilters'),false);
  assert(retries.every(params=>params.get("query.cond").includes('AND NOT')));
  $('ftype').value=ph.k;ctx.selectTrialTopic();
  assert.equal($('fage').value,"child");assert.equal($('fage').disabled,true);
  $('ftype').value='sickle-cell-disease';ctx.selectTrialTopic();
  assert.equal($('fage').value,"");assert.equal($('ageChild').disabled,false);
  assert.equal($('adultNote').hidden,true);assert.equal($('childNote').hidden,true);
  console.log('Trial Finder subtype, age, rare condition, recruitment, site, pagination and registry link checks passed');
}
run().catch(e=>{console.error(e);process.exitCode=1;});
