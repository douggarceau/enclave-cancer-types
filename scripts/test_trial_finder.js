// Run with node scripts/test_trial_finder.js. No live requests or personal data.
const fs=require('node:fs'), assert=require('node:assert/strict'), vm=require('node:vm');
const html=fs.readFileSync(__dirname+'/../finder.html','utf8');
const src=html.slice(html.indexOf('let HERE=null'),html.indexOf('\n}',html.indexOf('$("trialMore").addEventListener')));
const fields={}, $=id=>fields[id] ||= {value:"",hidden:false,addEventListener(){}};
const t={k:'pediatric-example',a:['pediatric'],q:['example']};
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
  if(url==='data/types.json')return {json:async()=>[t]};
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
  console.log('Trial Finder age, recruitment, location and pagination checks passed');
}
run().catch(e=>{console.error(e);process.exitCode=1;});
