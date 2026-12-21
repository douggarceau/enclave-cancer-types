/* Enclave research site (the Original Enclave layout). Adapted from oncology.js in
   douggarceau/irtc-site commit 7982661. Reads the verified research database:
   feeds/original/*.json is rebuilt from feeds/<diagnosis>.json by the daily update
   (scripts/update_feeds.py, build_original). */
(()=>{
'use strict';
const $=id=>document.getElementById(id);
const make=(tag,text,cls)=>{const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e};
function link(text,href,cls=''){
  const a=make('a',text,cls);
  if(/^https:\/\//.test(href)){a.href=href;a.target='_blank';a.rel='noopener noreferrer'}
  else if(/^feeds\/rss\/[\w-]+\.xml$/.test(href)||/^[\w-]+\.html(?:\?[\w=&-]*)?$/.test(href))a.href=href;
  return a;
}
const button=(name,act,cls)=>{const b=make('button',name,cls);b.type='button';b.onclick=act;return b};
const asDate=d=>new Date(d+'T12:00:00Z').toLocaleDateString('en-US',{year:'numeric',month:'short',day:'numeric',timeZone:'UTC'});
const fold=s=>(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/['’]/g,'').replace(/[^a-z0-9\u0080-\uffff]+/g,' ').trim();
const load=async name=>{const r=await fetch('feeds/original/'+name+'.json',{cache:'no-cache'});if(!r.ok)throw Error(name);return r.json()};
const channelNames={all:'All updates',trials:'Trial news',papers:'Journal articles',recruiting:'Recruiting'};
const getState=()=>new URLSearchParams(location.search);
let topic='all',view='all',limit=18,kind='',q='',period=365,topics=[],labels={},news=[],sites=[],directorySize=12,diagnoses=new Set();
const narrow=matchMedia('(max-width: 1040px)');
const sidebar=()=>{for(const id of ['cancerMenu','facilityMenu'])$(id).open=!narrow.matches};
sidebar();narrow.addEventListener('change',sidebar);
function restore(){
  const state=getState();
  topic=Object.hasOwn(labels,state.get('topic'))?state.get('topic'):'all';
  view=Object.hasOwn(channelNames,state.get('view'))?state.get('view'):'all';
  q=$('oQuery').value='';period=365;$('oDays').value='365';limit=18;
}
function change(t,v){
  topic=t;view=v;limit=18;q=$('oQuery').value='';
  if(t==='all'&&v==='all'){period=365;$('oDays').value='365'}
  const u=new URL(location.href);
  for(const [name,value] of [['topic',topic],['view',view]])value==='all'?u.searchParams.delete(name):u.searchParams.set(name,value);
  u.hash='';history.pushState({},'',u);
  if(narrow.matches){$('cancerMenu').open=false;$('facilityMenu').open=false}
  show('home');render();
  if($('oNews').getBoundingClientRect().top<52||narrow.matches)$('oHome').scrollIntoView({block:'start'});
}
/* Adult and childhood collections: id -> set of diagnosis ids (built in start()). */
let sets={},sections=[],held={};
const topicMatch=(n,key)=>key==='all'||(sets[key]?n.topics.some(k=>sets[key].has(k)):n.topics.includes(key));
const extraAliases={'childhood-low-grade-gliomas':['pediatric low-grade glioma','pediatric low-grade gliomas','pLGG']};
const typeNames=c=>[c.label,...(c.aliases||[]),...(extraAliases[c.id]||[])];
const typeExact=(c,text)=>typeNames(c).some(n=>fold(n)===text||fold(n.replace(/\s*\([^)]*\)/g,''))===text);
const isChild=c=>c.population==='pediatric';
const inView=r=>(view==='all'||r.channels.includes(view))&&r.date>=new Date(Date.now()-(period-1)*864e5).toISOString().slice(0,10);
const countFor=id=>news.filter(r=>topicMatch(r,id)&&inView(r)).length.toLocaleString('en-US');
function recount(){for(const b of $('oTree').querySelectorAll('button[data-subject]')){const n=b.querySelector('.o-num');if(n)n.textContent=countFor(b.dataset.subject)}}
function topicButton(t,child=false){
  const n=countFor(t.id);
  const b=button(t.label,()=>change(t.id,view),child?'o-sub':'o-choice');
  b.append(make('span',String(n),'o-num'));
  b.dataset.subject=t.id;return b
}
function menu(){
  const m=$('oTree');m.replaceChildren(topicButton({id:'all',label:labels.all}));
  for(const side of sections){
    const holder=collapsible({id:side.id,label:side.label},'o-section');
    const shown=g=>g.children.length===1?g.children[0].label:g.label;
    for(const g of side.groups.slice().sort((a,b)=>shown(a).localeCompare(shown(b),'en',{sensitivity:'base'}))){
      if(g.children.length===1){holder.kids.append(topicButton(g.children[0]));continue}
      const row=collapsible(g,'');row.kids.append(...g.children.map(c=>topicButton(c,true)));
      row.expand(g.id===topic||g.children.some(c=>c.id===topic));holder.kids.append(row.row)
    }
    holder.expand(side.id==='adult-cancers'?!childActive():childActive());
    m.append(holder.row)
  }
}
const childActive=()=>topic==='childhood-cancers'||sets['childhood-cancers'].has(topic)||topic.startsWith('childhood-');
function collapsible(t,cls){
  const row=make('div',null,('o-group '+cls).trim()),line=make('div',null,'o-line'),kids=make('div',null,'o-subs');
  const btn=topicButton(t),toggle=button('',()=>expand(kids.hidden),'o-toggle');
  toggle.setAttribute('aria-label',t.label+' subcategories');
  toggle.setAttribute('aria-controls','children-'+t.id);
  kids.id='children-'+t.id;
  function expand(open){kids.hidden=!open;toggle.setAttribute('aria-expanded',String(open))}
  btn.onclick=()=>{expand(true);change(t.id,view)};
  line.append(btn,toggle);row.append(line,kids);
  return {row,kids,expand}
}
function card(n){
  const a=make('article',null,'o-entry '+(n.trial?'o-registry':n.kind));
  const meta=make('div',null,'o-meta'),time=make('time',asDate(n.date));time.dateTime=n.date;
  meta.append(make('strong',n.label),time);
  const tag=n.topics.find(k=>k!==topic&&diagnoses.has(k))||n.topics.find(k=>k!==topic&&labels[k]);
  if(tag)meta.append(button(labels[tag],()=>change(tag,'all'),'o-cat'));
  if(n.flag&&n.flag!==n.label)meta.append(make('span',n.flag,'o-flag'));
  const h=make('h3');h.append(link(n.title,n.url));
  a.append(meta,h);
  if(n.summary){const p=make('p',n.summary,n.trial?'o-trial':'');p.setAttribute('translate','no');a.append(p)}
  if(n.limits)a.append(make('p',n.limits));
  const s=make('div',null,'o-source');
  s.append(link(n.trial?'ClinicalTrials.gov · '+n.source:n.source,n.url));
  if(n.about){s.append(' · ');s.append(link('Article this notice concerns',n.about))}
  a.append(s);return a
}
function draw(){
  const tokens=fold(q).split(' ').filter(Boolean);
  const cutoff=new Date(Date.now()-(period-1)*864e5).toISOString().slice(0,10);
  const list=news.filter(n=>topicMatch(n,topic)&&(view==='all'||n.channels.includes(view))&&n.date>=cutoff&&tokens.every(t=>n.search.includes(t)));
  $('oTotal').textContent=list.length.toLocaleString()+' update'+(list.length===1?'':'s')+' · '+(period===365?'Past year':'Past '+period+' days');
  $('oEntries').replaceChildren(...list.slice(0,limit).map(card));
  $('oMore').hidden=list.length<=limit;
  if(!list.length){
    const empty=make('div',null,'o-empty');
    empty.append(make('p','No matching updates in this period.'));
    if(view!=='all'||q||period!==365)empty.append(button('All updates for this topic',()=>{period=365;$('oDays').value='365';change(topic,'all')},'o-clear'));
    if(held[topic])empty.append(make('p',held[topic]));
    if(topic!=='all'){
      const term=labels[topic];
      const refs=make('p','Search the original databases for this topic. ');
      refs.append(link('PubMed','https://pubmed.ncbi.nlm.nih.gov/?sort=date&term='+encodeURIComponent(term)),' · ',
                  link('ClinicalTrials.gov','https://clinicaltrials.gov/search?cond='+encodeURIComponent(term)));empty.append(refs)
    }
    empty.append(button('Show all cancer types',()=>change('all','all'),'o-clear'));
    $('oEntries').append(empty)
  }
}
/* Cancer type dropdown: adult cancers A to Z first, then childhood cancers A to Z. */
function picker(){
  const box=$('oType');
  const kids=topics.flatMap(t=>t.children);
  const byName=(a,b)=>a.label.localeCompare(b.label,'en',{sensitivity:'base'});
  const group=(label,list)=>{const g=document.createElement('optgroup');g.label=label;g.append(...list.sort(byName).map(c=>new Option(c.label,c.id)));return g};
  box.replaceChildren(new Option('All cancer types','all'),new Option('All adult cancers','adult-cancers'),new Option('All childhood cancers','childhood-cancers'),
    group('Adult cancers A to Z',kids.filter(c=>!isChild(c))),group('Childhood cancers A to Z',kids.filter(isChild)));
  box.onchange=()=>change(box.value,view);
}
function pick(){
  const box=$('oType');
  box.querySelector('option[data-extra]')?.remove();
  if(![...box.options].some(o=>o.value===topic)){const o=new Option(labels[topic],topic);o.dataset.extra='1';box.options[0].after(o)}
  box.value=topic;
}
/* Cancer type search. Exact names, synonyms and abbreviations rank first and keep their
   exclusive siblings out (small cell vs non-small cell, Hodgkin vs non-Hodgkin); otherwise every
   query word must match a whole word of a name (the last word may be the start of one). */
function findTypes(query){
  const qf=fold(query);if(!qf)return [];
  const qt=qf.split(' '),scored=[];
  for(const c of topics.flatMap(t=>t.children)){
    let best=0;
    for(const name of typeNames(c)){
      const f=fold(name),words=f.split(' ');
      if(f===qf||fold(name.replace(/\s*\([^)]*\)/g,''))===qf){best=Math.max(best,100);continue}
      if(!qt.includes('non')&&words.some((w,i)=>words[i-1]==='non'&&qt.includes(w)))continue;
      const ok=qt.every((t,i)=>words.includes(t)||(i===qt.length-1&&t.length>=3&&words.some(w=>w.startsWith(t))));
      if(ok)best=Math.max(best,60-Math.min(20,words.length-qt.length))
    }
    if(best)scored.push([best,c])
  }
  const exact=scored.filter(([b])=>b===100).map(([,c])=>c);
  const kept=new Set(exact.flatMap(c=>c.exclusive||[]));
  return scored.filter(([b,c])=>b===100||!kept.has(c.id))
    .sort((a,b)=>b[0]-a[0]||isChild(a[1])-isChild(b[1])||a[1].label.localeCompare(b[1].label)).map(([,c])=>c);
}
/* Sidebar search: typing lists every matching cancer type; clearing restores the groups. */
function finder(){
  const input=$('oFind');
  input.addEventListener('input',()=>{
    const tokens=fold(input.value).split(' ').filter(Boolean);
    if(!tokens.length){menu();render();return}
    const hits=findTypes(input.value);
    $('oTree').replaceChildren(...(hits.length?hits.map(c=>topicButton(c,true)):[make('p','No cancer type matches. Try another spelling.','o-none')]));
    for(const b of $('oTree').querySelectorAll('button[data-subject]'))b.setAttribute('aria-pressed',String(b.dataset.subject===topic));
  });
  input.addEventListener('keydown',e=>{if(e.key==='Enter'){const b=$('oTree').querySelector('button[data-subject]');if(b)b.click()}});
}
function render(){
  $('oHeading').textContent=labels[topic];
  pick();
  $('oFilter').value=view;
  for(const b of $('oTree').querySelectorAll('button[data-subject]')){
    const active=b.dataset.subject===topic;
    b.setAttribute('aria-pressed',String(active));
    if(active&&b.classList.contains('o-sub')){
      const group=b.closest('.o-group');if(group){group.querySelector('.o-subs').hidden=false;group.querySelector('.o-toggle').setAttribute('aria-expanded','true')}
    }
  }
  for(const b of $('oModes').children)b.setAttribute('aria-pressed',String(b.dataset.mode===view));
  const rss=diagnoses.has(topic);
  $('oRSS').hidden=!rss;
  if(rss){$('oRSS').href='feeds/rss/'+topic+'.xml';$('oRSS').title=labels[topic]+' RSS'}
  tabs(view==='papers'?'research':view==='trials'?'trials':'home');
  recount();plain();draw()
}
function directory(){
  const tokens=fold($('dQuery').value).split(' ').filter(Boolean);
  const co=$('dCountry').value;
  const allowed={treatment:['Treatment','Care & research'],program:['Pediatric program','Shared care'],research:['Research lab','Care & research']};
  const filtered=sites.filter(s=>(!co||s.country===co)&&(!kind||allowed[kind].some(v=>s.types.has(v)))&&tokens.every(t=>s.search.includes(t)));
  const countries=new Set(filtered.map(s=>s.country)).size;
  $('dTotal').textContent=filtered.length.toLocaleString()+' listing'+(filtered.length===1?'':'s')+' · '+countries+' '+(countries===1?'country':'countries');
  const list=$('dList');
  list.replaceChildren(...filtered.slice(0,directorySize).map(s=>{
    const row=make('li');
    row.append(link(s.name,s.url),make('span',[s.city,s.region,s.country].filter(Boolean).join(', ')),make('small',s.kind+' · '+s.source));
    return row
  }));
  $('dMore').hidden=directorySize>=filtered.length;
  if(!filtered.length)list.append(make('li','No listings match. Try a country or another spelling.'))
}
async function setupDirectory(){
  const data=await load('sites');
  for(const s of data.items){s.types=new Set([s.kind]);s.search=fold([s.name,s.city,s.region,s.country,s.source].join(' '));sites.push(s)}
  sites.sort((a,b)=>fold(a.name).localeCompare(fold(b.name),'en',{ignorePunctuation:true}));
  $('dCountry').append(...[...new Set(sites.map(s=>s.country))].sort().map(c=>new Option(c,c)));
  const refilter=()=>{directorySize=12;kind=$('dKind').value;directory()};
  // Dropdowns answer on change (every browser) as well as input; the search box on every keystroke.
  for(const id of ['dCountry','dKind'])for(const ev of ['change','input'])$(id).addEventListener(ev,refilter);
  $('dQuery').addEventListener('input',refilter);
  $('dMore').onclick=()=>{directorySize+=30;directory()};
  $('dReset').onclick=()=>{kind=$('dQuery').value=$('dCountry').value=$('dKind').value='';directorySize=12;directory()};
  directory()
}
/* ---------- news ticker (as in the original) ---------- */
const MON3=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
function ticker(){
  const box=$('ticker');
  const items=news.filter(n=>!n.flag).slice(0,14);
  if(!items.length){box.hidden=true;return}
  const mk=()=>items.map(i=>{
    const d=new Date(i.date+'T12:00:00Z'),a=make('a',null,'tkitem');a.href=i.url;a.target='_blank';a.rel='noopener noreferrer';
    const tagName=i.trial?(i.label==='New trial'?'newtrial':'trialupd'):'paper';
    a.append(make('span',{paper:'PAPER',newtrial:'NEW TRIAL',trialupd:'TRIAL UPDATE'}[tagName],'tktag t-'+tagName),make('span',d.getUTCDate()+' '+MON3[d.getUTCMonth()],'tkdate'),i.title.length>110?i.title.slice(0,108)+'…':i.title);
    return a});
  const track=make('div',null,'tktrack');track.append(...mk(),...mk().map(a=>{a.setAttribute('aria-hidden','true');a.tabIndex=-1;return a}));
  track.style.setProperty('--tkdur',Math.max(90,items.length*16)+'s');
  const label=make('span',null,'tklabel');label.append(make('i'),'LATEST');
  const view=make('div',null,'tkview');view.append(track);
  const wrap=make('div',null,'wrap tkwrap');wrap.append(label,view);
  box.replaceChildren(wrap);box.hidden=false
}
/* ---------- meetings ---------- */
async function meetings(){
  const r=await fetch('data/conferences.json',{cache:'no-cache'});if(!r.ok)throw Error('meetings');
  const today=new Date().toISOString().slice(0,10);
  const list=(await r.json()).filter(c=>(c.end||c.start||'')>=today).sort((a,b)=>(a.start||'').localeCompare(b.start||''));
  $('mEntries').replaceChildren(...list.map(c=>{
    const a=make('article',null,'o-entry');
    const meta=make('div',null,'o-meta');
    const when=c.start?asDate(c.start)+(c.end&&c.end!==c.start?' to '+asDate(c.end):''):'Dates to be announced';
    meta.append(make('strong',c.ped?'Pediatric oncology meeting':'Cancer research meeting'),make('span',when));
    const h=make('h3');h.append(link(c.n,c.url));
    a.append(meta,h,make('p',[c.org,c.where].filter(Boolean).join(' · ')));
    for(const d of c.dl||[])if((d.d||'').slice(0,10)>=today)a.append(make('p',(d.t||'Deadline')+': '+asDate(d.d.slice(0,10))));
    return a}));
  if(!list.length)$('mEntries').append(make('p','No upcoming meetings are listed.','o-empty'))
}
/* ---------- navigation bar ---------- */
function tabs(name){for(const b of document.querySelectorAll('.fbtab')){const on=b.dataset.view===name;b.classList.toggle('on',on);on?b.setAttribute('aria-current','page'):b.removeAttribute('aria-current')}}
function show(section){$('oHome').hidden=section!=='home';$('oMeet').hidden=section!=='meetings';$('oRes').hidden=section!=='resources'}
/* ---------- resources for everyday readers (links checked daily by the update) ---------- */
let res=null;
function resLinks(list){
  return list.map(l=>{const li=make('li'),a=link(l.t,l.u);li.append(a,make('small',l.src+(l.note?' · '+l.note:'')));return li})
}
function plain(){
  const links=res&&diagnoses.has(topic)?res.types[topic]||[]:[];
  $('oPlain').hidden=!links.length;
  $('oPlainList').replaceChildren(...resLinks(links));
}
function resources(){
  if(!res){$('rEntries').replaceChildren(make('p','Resources could not load. Refresh the page.','o-empty'));return}
  $('rEntries').replaceChildren(...res.groups.flatMap(g=>{const ul=make('ul',null,'o-rlist');ul.append(...resLinks(g.links));return [make('h3',g.h),ul]}));
  const box=$('rType');
  if(box.options.length<2){
    const kids=topics.flatMap(t=>t.children).sort((a,b)=>a.label.localeCompare(b.label));
    const group=(label,list)=>{const g=document.createElement('optgroup');g.label=label;g.append(...list.map(c=>new Option(c.label,c.id)));return g};
    box.append(group('Adult cancers A to Z',kids.filter(c=>!isChild(c))),group('Childhood cancers A to Z',kids.filter(isChild)));
    box.onchange=()=>{const links=res.types[box.value]||[];$('rTypeLinks').hidden=!links.length;$('rTypeLinks').replaceChildren(...resLinks(links))};
  }
  if(diagnoses.has(topic)&&!box.value){box.value=topic;box.onchange()}
}
function openResources(){show('resources');tabs('resources');history.replaceState({},'',location.pathname+location.search+'#resources');resources();$('oRes').scrollIntoView({block:'start'})}
for(const b of document.querySelectorAll('.fbtab'))b.addEventListener('click',()=>{
  const v=b.dataset.view;
  if(v==='resources'){openResources();return}
  if(v==='meetings'){show('meetings');tabs('meetings');history.replaceState({},'',location.pathname+location.search+'#meetings');meetings().catch(()=>$('mEntries').replaceChildren(make('p','Meetings could not load. Refresh the page.','o-empty')));return}
  if(location.hash)history.replaceState({},'',location.pathname+location.search);
  if(v==='groups'){show('home');tabs('groups');const m=$('cancerMenu');m.open=true;m.scrollIntoView({block:'start'});m.querySelector('summary').focus();return}
  change(v==='research'?topic:topic,v==='research'?'papers':v==='trials'?'trials':'all')
});
$('helpBtn').onclick=()=>{const d=$('helpDlg');d.showModal?d.showModal():d.setAttribute('open','')};
/* ---------- search box in the bar ---------- */
/* ---------- the search box in the bar: searches everything on Enclave ---------- */
let confs=null;
async function loadMeetings(){
  if(confs)return confs;
  try{const r=await fetch('data/conferences.json',{cache:'no-cache'});confs=r.ok?await r.json():[]}catch(e){confs=[]}
  const today=new Date().toISOString().slice(0,10);
  confs=confs.filter(c=>(c.end||c.start||'')>=today).map(c=>({...c,search:fold([c.n,c.org,c.where].join(' '))}));
  return confs
}
function searchAll(text){
  const tokens=fold(text).split(' ').filter(Boolean);
  const has=str=>tokens.every(t=>str.includes(t));
  const types=findTypes(text);
  const exactTypes=types.filter(c=>typeExact(c,fold(text)));
  const exact=exactTypes.length===1?exactTypes[0]:null;
  const updates=news.filter(n=>exact?topicMatch(n,exact.id):has(n.search)).sort((a,b)=>has(fold(b.title))-has(fold(a.title))||b.date.localeCompare(a.date));
  const facilities=sites.filter(x=>has(x.search));
  const meets=(confs||[]).filter(c=>has(c.search));
  const links=res?res.groups.flatMap(g=>g.links).filter(l=>has(fold(l.t+' '+l.src))):[];
  return {tokens,types,exact,updates,facilities,meets,links}
}
function showUpdates(text,exact){
  period=365;$('oDays').value='365';
  change(exact?.id||'all','all');
  if(!exact){q=$('oQuery').value=text;limit=18;draw()}
  $('oNews').scrollIntoView({block:'start'})
}
function showFacilities(text){
  show('home');tabs('home');
  $('dQuery').value=text;$('dCountry').value=$('dKind').value=kind='';directorySize=12;directory();
  const m=$('facilityMenu');m.open=true;m.scrollIntoView({block:'start'})
}
function searchBar(){
  const input=$('gsearch'),box=$('gsres');
  const close=()=>{box.hidden=true};
  const run=()=>{
    const text=input.value.trim(),found=searchAll(text);
    if(!found.tokens.length){close();return}
    const parts=[],more=(label,fn)=>{const b=button(label,()=>{close();fn()});b.className='gs-more';return b};
    if(found.types.length){parts.push(make('h4','Cancer types'));for(const c of found.types.slice(0,6))parts.push(button(c.label,()=>{close();input.value='';change(c.id,'all')}))}
    if(found.updates.length){
      parts.push(make('h4','Research and trial updates'));
      for(const n of found.updates.slice(0,5)){const a=link(n.title,n.url);a.append(make('small',n.label+' · '+asDate(n.date)));parts.push(a)}
      if(found.updates.length>5)parts.push(more('Show all '+found.updates.length.toLocaleString('en-US')+' matching updates',()=>showUpdates(text,found.exact)))
    }
    if(found.facilities.length){
      parts.push(make('h4','Worldwide facilities'));
      for(const x of found.facilities.slice(0,3)){const a=link(x.name,x.url);a.append(make('small',[x.city,x.region,x.country].filter(Boolean).join(', ')));parts.push(a)}
      if(found.facilities.length>3)parts.push(more('Show all '+found.facilities.length+' matching facilities',()=>showFacilities(text)))
    }
    if(found.meets.length){
      parts.push(make('h4','Scientific meetings'));
      for(const c of found.meets.slice(0,3)){const a=link(c.n,c.url);a.append(make('small',[c.start?asDate(c.start):'',c.where].filter(Boolean).join(' · ')));parts.push(a)}
    }
    if(found.links.length){
      parts.push(make('h4','Resources'));
      for(const l of found.links.slice(0,4)){const a=link(l.t,l.u);a.append(make('small',l.src));parts.push(a)}
    }
    if(!parts.length)parts.push(make('h4','No matches. Try another spelling or a shorter word.'));
    box.replaceChildren(...parts);box.hidden=false
  };
  input.addEventListener('input',run);
  input.addEventListener('focus',()=>{loadMeetings();if(input.value.trim())run()});
  input.addEventListener('keydown',e=>{
    if(e.key==='Escape'){close();input.blur();return}
    if(e.key!=='Enter')return;
    e.preventDefault();
    const text=input.value.trim(),found=searchAll(text);
    if(!found.tokens.length)return;
    const type=found.exact||(found.types.length===1?found.types[0]:null);
    close();input.blur();
    if(type){input.value='';change(type.id,'all')}
    else if(found.updates.length)showUpdates(text);
    else if(found.facilities.length)showFacilities(text);
    else run();
  });
  document.addEventListener('click',e=>{if(!e.target.closest('.gsearch'))close()});
}
async function start(){
  const [tree,data]=await Promise.all([load('topics'),load('latest')]);
  res=await load('resources').catch(()=>null);
  topics=tree.groups.slice().sort((a,b)=>a.label.localeCompare(b.label));
  for(const t of topics)t.children.sort((a,b)=>a.label.localeCompare(b.label,'en',{sensitivity:'base'}));
  labels={all:'All cancer types'};
  for(const t of topics)for(const x of [t,...t.children])labels[x.id]=x.label;
  for(const t of topics)for(const x of t.children){diagnoses.add(x.id);if(x.held)held[x.id]=x.held}
  sections=[['adult-cancers','Adult cancers',c=>!isChild(c)],['childhood-cancers','Childhood cancers',isChild]].map(([id,label,keep])=>{
    const groups=topics.map(t=>({id:id.split('-')[0]+'-'+t.id,base:t.label,children:t.children.filter(keep)})).filter(g=>g.children.length);
    for(const g of groups){g.label=g.base;labels[g.id]=label+': '+g.base;sets[g.id]=new Set(g.children.map(c=>c.id))}
    labels[id]=label;sets[id]=new Set(groups.flatMap(g=>g.children.map(c=>c.id)));
    return {id,label,groups}
  });
  news=data.items.filter(n=>n.date>=new Date(Date.now()-364*864e5).toISOString().slice(0,10)).map(n=>({...n,search:fold([n.title,n.summary,n.source,n.label,...n.topics.filter(t=>diagnoses.has(t)).map(t=>labels[t])].join(' '))}));
  restore();menu();picker();finder();
  $('oFilter').append(...Object.entries(channelNames).map(([k,v])=>new Option(v,k)));
  $('oFilter').onchange=e=>change(topic,e.target.value);
  for(const [k,v] of Object.entries(channelNames)){const b=button(v,()=>change(topic,k));b.dataset.mode=k;$('oModes').append(b)}
  $('oQuery').oninput=e=>{q=e.target.value;limit=18;draw()};
  $('oDays').onchange=e=>{period=Number(e.target.value);limit=18;recount();draw()};
  $('oMore').onclick=()=>{limit+=24;draw()};
  $('oBrainTrials').onclick=()=>change('all','recruiting');
  $('oStamp').textContent='Feed updated '+new Date(data.updated).toLocaleString('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'});
  $('oSources').textContent=Object.entries(data.sources||{}).map(([k,v])=>{
    const s=typeof v==='string'?{last:v}:(v||{});
    const when=s.last?new Date(s.last).toLocaleString('en-US',{month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'}):'no successful check on record';
    return k+' · last successful check '+when+(s.note?' · '+(s.partial?'Partial: ':'')+s.note:'')}).join('\n');
  addEventListener('popstate',()=>{restore();menu();render()});
  render();ticker();searchBar();
  if(location.hash==='#meetings')document.querySelector('.fbtab[data-view="meetings"]').click();
  else if(location.hash==='#resources')openResources();
  else if(location.hash==='#groups')document.querySelector('.fbtab[data-view="groups"]').click();
  setupDirectory().catch(()=>{$('dNote').hidden=false})
}
start().catch(()=>{$('oTotal').textContent='The feed could not load. Refresh the page.';$('dNote').hidden=false});
})();
