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
const topicMatch=(n,key)=>key==='all'||n.topics.includes(key);
function topicButton(t,child=false){
  const n=news.filter(r=>topicMatch(r,t.id)).length.toLocaleString('en-US');
  const b=button(t.label,()=>change(t.id,view),child?'o-sub':'o-choice');
  b.append(make('span',String(n),'o-num'));
  b.dataset.subject=t.id;return b
}
function menu(){
  const m=$('oTree');m.replaceChildren(topicButton({id:'all',label:labels.all}));
  for(const t of topics){
    if(!t.children.length){m.append(topicButton(t));continue}
    const row=make('div',null,'o-group'),line=make('div',null,'o-line'),kids=make('div',null,'o-subs');
    const btn=topicButton(t),toggle=button('',()=>expand(kids.hidden),'o-toggle');
    toggle.setAttribute('aria-label',t.label+' subcategories');
    toggle.setAttribute('aria-controls','children-'+t.id);
    kids.id='children-'+t.id;
    function expand(open){kids.hidden=!open;toggle.setAttribute('aria-expanded',String(open))}
    btn.onclick=()=>{expand(true);change(t.id,view)};
    line.append(btn,toggle);kids.append(...t.children.map(c=>topicButton(c,true)));
    expand(t.id===topic||t.children.some(c=>c.id===topic));
    row.append(line,kids);m.append(row)
  }
}
function card(n){
  const a=make('article',null,'o-entry '+(n.trial?'o-registry':n.kind));
  const meta=make('div',null,'o-meta'),time=make('time',asDate(n.date));time.dateTime=n.date;
  meta.append(make('strong',n.label),time);
  const tag=n.topics.find(k=>k!==topic&&diagnoses.has(k))||n.topics.find(k=>k!==topic&&labels[k]);
  if(tag)meta.append(button(labels[tag],()=>change(tag,'all'),'o-cat'));
  if(n.flag)meta.append(make('span',n.flag,'o-flag'));
  const h=make('h3');h.append(link(n.title,n.url));
  a.append(meta,h);
  if(n.summary){const p=make('p',n.summary,n.trial?'o-trial':'');p.setAttribute('translate','no');a.append(p)}
  if(n.limits)a.append(make('p',n.limits));
  const s=make('div',null,'o-source');
  s.append(link(n.trial?'ClinicalTrials.gov · '+n.source:n.source,n.url));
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
function render(){
  $('oHeading').textContent=labels[topic];
  $('oFilter').value=view;
  for(const b of $('oTree').querySelectorAll('button[data-subject]')){
    const active=b.dataset.subject===topic;
    b.setAttribute('aria-pressed',String(active));
    if(active&&b.classList.contains('o-sub')){
      const group=b.closest('.o-group');group.querySelector('.o-subs').hidden=false;group.querySelector('.o-toggle').setAttribute('aria-expanded','true')
    }
  }
  for(const b of $('oModes').children)b.setAttribute('aria-pressed',String(b.dataset.mode===view));
  const rss=diagnoses.has(topic);
  $('oRSS').hidden=!rss;
  if(rss){$('oRSS').href='feeds/rss/'+topic+'.xml';$('oRSS').title=labels[topic]+' RSS'}
  tabs(view==='papers'?'research':view==='trials'?'trials':'home');
  draw()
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
  for(const id of ['dCountry','dKind','dQuery'])$(id).addEventListener('input',()=>{directorySize=12;kind=$('dKind').value;directory()});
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
function show(section){$('oHome').hidden=section==='meetings';$('oMeet').hidden=section!=='meetings'}
for(const b of document.querySelectorAll('.fbtab'))b.addEventListener('click',()=>{
  const v=b.dataset.view;
  if(v==='meetings'){show('meetings');tabs('meetings');history.replaceState({},'',location.pathname+location.search+'#meetings');meetings().catch(()=>$('mEntries').replaceChildren(make('p','Meetings could not load. Refresh the page.','o-empty')));return}
  if(location.hash)history.replaceState({},'',location.pathname+location.search);
  if(v==='groups'){show('home');tabs('groups');const m=$('cancerMenu');m.open=true;m.scrollIntoView({block:'start'});m.querySelector('summary').focus();return}
  change(v==='research'?topic:topic,v==='research'?'papers':v==='trials'?'trials':'all')
});
$('helpBtn').onclick=()=>{const d=$('helpDlg');d.showModal?d.showModal():d.setAttribute('open','')};
/* ---------- search box in the bar ---------- */
function searchBar(){
  const input=$('gsearch'),box=$('gsres');
  const close=()=>{box.hidden=true};
  input.addEventListener('input',()=>{
    const tokens=fold(input.value).split(' ').filter(Boolean);
    if(!tokens.length){close();return}
    const types=Object.entries(labels).filter(([k,l])=>k!=='all'&&tokens.every(t=>fold(l).includes(t))).slice(0,6);
    const hits=news.filter(n=>tokens.every(t=>n.search.includes(t))).slice(0,6);
    const parts=[];
    if(types.length){parts.push(make('h4','Cancer types'));for(const [k,l] of types)parts.push(button(l,()=>{close();input.value='';change(k,'all')}))}
    if(hits.length){parts.push(make('h4','Updates'));for(const n of hits){const a=link(n.title,n.url);a.append(make('small',n.label+' · '+asDate(n.date)));parts.push(a)}}
    if(!parts.length)parts.push(make('h4','No matches'));
    box.replaceChildren(...parts);box.hidden=false
  });
  input.addEventListener('keydown',e=>{if(e.key==='Escape'){close();input.blur()}});
  document.addEventListener('click',e=>{if(!e.target.closest('.gsearch'))close()});
}
async function start(){
  const [tree,data]=await Promise.all([load('topics'),load('latest')]);
  topics=tree.groups;labels={all:'All cancer types'};
  for(const t of topics)for(const x of [t,...t.children])labels[x.id]=x.label;
  for(const t of topics)for(const x of t.children)diagnoses.add(x.id);
  news=data.items.filter(n=>n.date>=new Date(Date.now()-364*864e5).toISOString().slice(0,10)).map(n=>({...n,search:fold([n.title,n.summary,n.source,n.label,...n.topics.map(t=>labels[t])].join(' '))}));
  restore();menu();
  $('oFilter').append(...Object.entries(channelNames).map(([k,v])=>new Option(v,k)));
  $('oFilter').onchange=e=>change(topic,e.target.value);
  for(const [k,v] of Object.entries(channelNames)){const b=button(v,()=>change(topic,k));b.dataset.mode=k;$('oModes').append(b)}
  $('oQuery').oninput=e=>{q=e.target.value;limit=18;draw()};
  $('oDays').onchange=e=>{period=Number(e.target.value);limit=18;draw()};
  $('oMore').onclick=()=>{limit+=24;draw()};
  $('oBrainTrials').onclick=()=>change('brain','trials');
  $('oStamp').textContent='Feed updated '+new Date(data.updated).toLocaleString('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'});
  $('oSources').textContent=Object.entries(data.sources).map(([k,t])=>k+' · '+(t?new Date(t).toLocaleString():'unavailable')).join('\n');
  addEventListener('popstate',()=>{restore();menu();render()});
  render();ticker();searchBar();
  if(location.hash==='#meetings')document.querySelector('.fbtab[data-view="meetings"]').click();
  else if(location.hash==='#groups')document.querySelector('.fbtab[data-view="groups"]').click();
  setupDirectory().catch(()=>{$('dNote').hidden=false})
}
start().catch(()=>{$('oTotal').textContent='The feed could not load. Refresh the page.';$('dNote').hidden=false});
})();
