
{
const say=window.speechSynthesis, lb=document.getElementById("listenBtn"), ll=document.getElementById("listenLabel");
if(!say||!lb){if(lb)lb.hidden=true;}else{
  const stop=()=>{say.cancel();ll.textContent="Listen";lb.setAttribute("aria-pressed","false");};
  const text=()=>{const sel=String(getSelection()||"").trim();if(sel)return sel;
    const m=document.querySelector("main").cloneNode(true);
    m.querySelectorAll("button,select,form,.share,.pmenu,script,style,.more,[hidden]").forEach(e=>e.remove());
    return m.innerText.replace(/\s+\n/g,"\n").trim();};
  lb.addEventListener("click",()=>{
    if(say.speaking){stop();return;}
    const parts=text().split(/(?<=[.!?])\s+|\n+/).map(s=>s.trim()).filter(Boolean);
    if(!parts.length)return;
    const v=say.getVoices().find(v=>/en(-|_)US/i.test(v.lang)&&/natural|enhanced|premium|google/i.test(v.name))||say.getVoices().find(v=>/^en/i.test(v.lang));
    parts.forEach((s,i)=>{const u=new SpeechSynthesisUtterance(s);if(v)u.voice=v;u.rate=0.95;if(i===parts.length-1)u.onend=stop;say.speak(u);});
    ll.textContent="Stop";lb.setAttribute("aria-pressed","true");
  });
  addEventListener("pagehide",()=>say.cancel());
}
const LANGS=[["en","English"],["es","Español (Spanish)"],["zh-CN","中文 (Chinese)"],["ko","한국어 (Korean)"],["vi","Tiếng Việt (Vietnamese)"],["tl","Tagalog"],["ar","العربية (Arabic)"],["ru","Русский (Russian)"],["pt","Português (Portuguese)"],["ht","Kreyòl ayisyen (Haitian Creole)"]],ALL=[["af", "Afrikaans"], ["sq", "Albanian"], ["am", "Amharic"], ["ar", "Arabic"], ["hy", "Armenian"], ["az", "Azerbaijani"], ["eu", "Basque"], ["be", "Belarusian"], ["bn", "Bengali"], ["bs", "Bosnian"], ["bg", "Bulgarian"], ["my", "Burmese"], ["ca", "Catalan"], ["ceb", "Cebuano"], ["ny", "Chichewa"], ["zh-CN", "Chinese (Simplified)"], ["zh-TW", "Chinese (Traditional)"], ["co", "Corsican"], ["hr", "Croatian"], ["cs", "Czech"], ["da", "Danish"], ["nl", "Dutch"], ["eo", "Esperanto"], ["et", "Estonian"], ["fi", "Finnish"], ["fr", "French"], ["fy", "Frisian"], ["gl", "Galician"], ["ka", "Georgian"], ["de", "German"], ["el", "Greek"], ["gu", "Gujarati"], ["ht", "Haitian Creole"], ["ha", "Hausa"], ["haw", "Hawaiian"], ["iw", "Hebrew"], ["hi", "Hindi"], ["hmn", "Hmong"], ["hu", "Hungarian"], ["is", "Icelandic"], ["ig", "Igbo"], ["id", "Indonesian"], ["ga", "Irish"], ["it", "Italian"], ["ja", "Japanese"], ["jw", "Javanese"], ["kn", "Kannada"], ["kk", "Kazakh"], ["km", "Khmer"], ["rw", "Kinyarwanda"], ["ko", "Korean"], ["ku", "Kurdish"], ["ky", "Kyrgyz"], ["lo", "Lao"], ["la", "Latin"], ["lv", "Latvian"], ["lt", "Lithuanian"], ["lb", "Luxembourgish"], ["mk", "Macedonian"], ["mg", "Malagasy"], ["ms", "Malay"], ["ml", "Malayalam"], ["mt", "Maltese"], ["mi", "Maori"], ["mr", "Marathi"], ["mn", "Mongolian"], ["ne", "Nepali"], ["no", "Norwegian"], ["or", "Odia"], ["ps", "Pashto"], ["fa", "Persian"], ["pl", "Polish"], ["pt", "Portuguese"], ["pa", "Punjabi"], ["ro", "Romanian"], ["ru", "Russian"], ["sm", "Samoan"], ["gd", "Scottish Gaelic"], ["sr", "Serbian"], ["st", "Sesotho"], ["sn", "Shona"], ["sd", "Sindhi"], ["si", "Sinhala"], ["sk", "Slovak"], ["sl", "Slovenian"], ["so", "Somali"], ["es", "Spanish"], ["su", "Sundanese"], ["sw", "Swahili"], ["sv", "Swedish"], ["tl", "Tagalog (Filipino)"], ["tg", "Tajik"], ["ta", "Tamil"], ["tt", "Tatar"], ["te", "Telugu"], ["th", "Thai"], ["tr", "Turkish"], ["tk", "Turkmen"], ["uk", "Ukrainian"], ["ur", "Urdu"], ["ug", "Uyghur"], ["uz", "Uzbek"], ["vi", "Vietnamese"], ["cy", "Welsh"], ["xh", "Xhosa"], ["yi", "Yiddish"], ["yo", "Yoruba"], ["zu", "Zulu"]];
const lgb=document.getElementById("langBtn"),lgm=document.getElementById("langMenu"),lgl=document.getElementById("langLinks");
if(lgb){
  const h=location.hostname, onTr=/translate\.goog$/.test(h), onSite=/(^|\.)enclavecancer\.com$|^douggarceau\.github\.io$/.test(h);
  const path=(onTr||onSite)?location.pathname.replace(/^\/enclave-cancer-types\//,"/"):"/";
  const qs=new URLSearchParams((onTr||onSite)?location.search:""), cur=qs.get("_x_tr_tl")||"en";
  [...qs.keys()].filter(k=>!["t","age"].includes(k)||!/^[a-z0-9_-]{1,120}$/i.test(qs.get(k))||qs.getAll(k).length!==1).forEach(k=>qs.delete(k));
  const q=qs.toString();
  const url=c=>c==="en"?"https://enclavecancer.com"+path+(q?"?"+q:""):"https://enclavecancer-com.translate.goog"+path+"?"+(q?q+"&":"")+"_x_tr_sl=en&_x_tr_tl="+c+"&_x_tr_hl="+c+"&_x_tr_pto=wapp";
  const link=([c,n])=>'<a href="'+url(c)+'" lang="'+c+'"'+(c===cur?' aria-current="true"':'')+'>'+n+'</a>';
  lgl.innerHTML=LANGS.map(link).join("")+'<p class="lall">All languages</p>'+ALL.map(link).join("");
  const EN=()=>["https:/","/enclave","cancer.com"].join("")+path+(q?"?"+q:"");
  document.addEventListener("click",e=>{const a=e.target.closest('a.toEn,#langLinks a[lang="en"]');if(!a||!onTr)return;e.preventDefault();e.stopPropagation();window.location.href=EN();},true);
  if(onTr&&cur!=="en"){const eb=document.createElement("a");eb.href=url("en");eb.className="toEn notranslate";eb.setAttribute("translate","no");eb.setAttribute("lang","en");eb.textContent="Return to English";
    document.body.insertBefore(eb,document.body.firstChild);}
  const rq=document.getElementById("readIn");
  if(rq)rq.innerHTML='<span>Read this site in:</span> '+LANGS.slice(1,6).map(([c,n])=>'<a href="'+url(c)+'" lang="'+c+'">'+n.split(" (")[0]+'</a>').join(" ")+' <button type="button" id="moreLangs">More languages</button>';
  document.getElementById("moreLangs")?.addEventListener("click",e=>{e.stopPropagation();lgm.hidden=false;lgb.setAttribute("aria-expanded","true");lgb.scrollIntoView({block:"nearest"});});
  lgb.addEventListener("click",()=>{lgm.hidden=!lgm.hidden;lgb.setAttribute("aria-expanded",!lgm.hidden);});
  document.addEventListener("click",e=>{if(!e.target.closest("#langBtn")&&!e.target.closest("#langMenu")){lgm.hidden=true;lgb.setAttribute("aria-expanded","false");}});
}
const sb=document.getElementById("sizeBtn"),sl=document.getElementById("sizeLabel"),Z=[1,1.15,1.3];
let z=0;try{z=Math.max(0,Z.indexOf(+localStorage.getItem("enclaveZoom")));}catch(_){}
const apply=()=>{document.body.style.zoom=Z[z];sl.textContent=["Enlarge text","Enlarge more","Normal size"][z];};
if(sb){apply();sb.addEventListener("click",()=>{z=(z+1)%Z.length;apply();try{localStorage.setItem("enclaveZoom",Z[z]);}catch(_){}});}
const hb=document.getElementById("hcBtn"),hl=document.getElementById("hcLabel");
const hset=()=>{const on=document.documentElement.classList.contains("hc");hl.textContent=on?"Normal contrast":"High contrast";hb.setAttribute("aria-pressed",on);};
const db=document.getElementById("dkBtn"),dl=document.getElementById("dkLabel"),de=document.documentElement;
const dset=()=>{const on=de.classList.contains("dark");dl.textContent=on?"Day mode":"Night mode";db.setAttribute("aria-pressed",on);};
if(hb){hset();hb.addEventListener("click",()=>{const on=de.classList.toggle("hc");if(on)de.classList.remove("dark");try{localStorage.setItem("enclaveContrast",on?"1":"0");if(on)localStorage.setItem("enclaveDark","0");}catch(_){}hset();if(db)dset();});}
if(db){dset();db.addEventListener("click",()=>{const on=de.classList.toggle("dark");if(on)de.classList.remove("hc");try{localStorage.setItem("enclaveDark",on?"1":"0");if(on)localStorage.setItem("enclaveContrast","0");}catch(_){}dset();if(hb)hset();});}
try{const n=(JSON.parse(localStorage.getItem("enclaveList")||"{}").items||[]).length,ml=document.getElementById("myListLink");if(ml&&n)ml.textContent="My List ("+n+")";}catch(_){}
const ab=document.getElementById("appBtn");let dp=null;
addEventListener("beforeinstallprompt",e=>{e.preventDefault();dp=e;});
const standalone=matchMedia("(display-mode: standalone)").matches||navigator.standalone;
if(ab&&standalone)ab.parentElement.hidden=true;
if(ab)ab.addEventListener("click",()=>{
  let box=document.getElementById("appBox");if(box){box.remove();return;}
  const ua=navigator.userAgent,ios=/iPad|iPhone|iPod/.test(ua)||(navigator.platform==="MacIntel"&&navigator.maxTouchPoints>1),android=/Android/i.test(ua),mac=/Macintosh/.test(ua)&&!ios,safari=/Safari/.test(ua)&&!/Chrome|Chromium|Edg|CriOS|FxiOS/.test(ua),firefox=/Firefox|FxiOS/.test(ua);
  let how;
  if(ios)how="<p>On iPhone or iPad, open Enclave in Safari, tap the Share button (the square with an arrow pointing up), then tap <b>Add to Home Screen</b> and <b>Add</b>.</p><p>The Enclave app then has its own icon on your Home Screen and opens full screen.</p>";
  else if(dp)how="<p>Install Enclave as an app on this "+(android?"phone":"computer")+". It gets its own icon and opens in its own window.</p><button type=\"button\" class=\"pbtn\" id=\"appInstall\">Install the Enclave app</button>";
  else if(android)how="<p>On Android, open Enclave in Chrome, tap the menu (three dots at the top right), then tap <b>Install app</b> or <b>Add to Home screen</b>.</p>";
  else if(mac&&safari)how="<p>On a Mac in Safari, choose <b>File</b>, then <b>Add to Dock</b>. Enclave then opens from the Dock like any other app.</p>";
  else if(firefox)how="<p>Firefox does not install apps. Open Enclave in Chrome, Edge or Safari to install it.</p>";
  else how="<p>On a computer in Chrome or Edge, click the install icon at the right end of the address bar, or open the browser menu and choose <b>Install Enclave</b>. Enclave then opens in its own window and can sit in your dock or taskbar.</p>";
  box=document.createElement("div");box.id="appBox";box.className="appbox";box.setAttribute("role","dialog");box.setAttribute("aria-label","Get the Enclave app");
  box.innerHTML='<button type="button" class="x" aria-label="Close">×</button><h2>Get the Enclave App</h2>'+how;
  document.body.appendChild(box);box.querySelector(".x").addEventListener("click",()=>box.remove());
  const ib=document.getElementById("appInstall");if(ib)ib.addEventListener("click",async()=>{dp.prompt();await dp.userChoice;dp=null;box.remove();});
});
{
const T="enclaveTesterOptIn",F="enclaveFeedback",D="enclaveFbSkip";
const opt=document.getElementById("testerOpt"),li=document.getElementById("fbLi");
const enabled=()=>{try{return localStorage.getItem(T)==="1";}catch(_){return false;}};
function syncTester(){const on=enabled();if(li)li.hidden=!on;if(opt)opt.checked=on;}
syncTester();
if(opt)opt.addEventListener("change",()=>{
  try{
    if(opt.checked)localStorage.setItem(T,"1");
    else{localStorage.removeItem(T);localStorage.removeItem(D);}
    document.getElementById("testerResult").textContent=opt.checked?"Reminders are on in this browser.":"Reminders are off.";
  }catch(_){document.getElementById("testerResult").textContent="This browser could not save the setting.";}
  syncTester();
});
const date=()=>{const d=new Date();return d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");};
function remind(){
  const bar=document.getElementById("fbReminder");if(bar)bar.remove();syncTester();
  if(opt||!enabled())return;
  try{
    if(localStorage.getItem(D)===date()||JSON.parse(localStorage.getItem(F)||"[]").some(f=>f.date===date()))return;
    const box=document.createElement("div");box.id="fbReminder";box.className="wrap";
    box.innerHTML='<p><a href="feedback.html">Give daily feedback</a> &nbsp; <button type="button">Skip today</button> &nbsp; <a href="feedback.html#testerOpt">Reminder settings</a></p>';
    box.querySelector("button").onclick=()=>{box.remove();try{localStorage.setItem(D,date());}catch(_){}};
    document.getElementById("enclaveStatus").after(box);
  }catch(_){}
}
addEventListener("pageshow",remind);addEventListener("storage",remind);
}
if("serviceWorker" in navigator&&/^(?:www\.)?enclavecancer\.com$/.test(location.hostname)){
  const info=document.getElementById("enclaveStatus");
  let earliest=Number(info.dataset.download)||Infinity;
  const offline=()=>{
    const date=Number.isFinite(earliest)?" Oldest saved copy used on this page was downloaded "+new Date(earliest).toLocaleString()+".":"";
    info.hidden=false;info.textContent="Offline or interrupted connection."+date+" Some information may be outdated or missing. Reconnect and reload before relying on trial status or deadlines.";
  };
  navigator.serviceWorker.addEventListener("message",e=>{
    if(e.data?.kind!=="enclave-offline")return;
    if(e.data.at>0)earliest=Math.min(earliest,e.data.at);
    offline();
  });
  if(!navigator.onLine||Number.isFinite(earliest))offline();addEventListener("offline",offline);
  navigator.serviceWorker.register("sw.js",{updateViaCache:"none"}).catch(()=>{});
}
}

;

{
const SEL="main";
let TERMS=null,RX=null,BUSY=false;
const SKIP="button,select,option,input,textarea,label,script,style,.term,.gpop,.pmenu,.share,.readin,.crumb,.tnote,.ages,.letters,.bar,.fbar,.nctl,.acts,.sigbox,.cite,.gctl,.nomark,.shr,.qsheet,.appbox";
function mark(root){
  if(!RX)return;
  const blocks=root.querySelectorAll("a,p,li,h1,h3,span,em,b");
  const done=new WeakMap();
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT,{acceptNode:n=>(!n.nodeValue.trim()||n.parentElement.closest(SKIP))?NodeFilter.FILTER_REJECT:NodeFilter.FILTER_ACCEPT});
  const nodes=[];while(walker.nextNode())nodes.push(walker.currentNode);
  for(const n of nodes){
    const blk=n.parentElement.closest("a,p,li,h1,h3")||n.parentElement;
    let seen=done.get(blk);if(!seen){seen=new Set();done.set(blk,seen);}
    const txt=n.nodeValue;RX.lastIndex=0;let m,last=0,frag=null;
    while((m=RX.exec(txt))){const key=m[1].toLowerCase();if(seen.has(key))continue;seen.add(key);
      frag=frag||document.createDocumentFragment();frag.append(txt.slice(last,m.index));
      const s=document.createElement("span");s.className="term";s.tabIndex=0;s.setAttribute("role","button");s.dataset.t=key;s.textContent=m[1];frag.append(s);last=m.index+m[1].length;}
    if(frag){frag.append(txt.slice(last));n.replaceWith(frag);}
  }
}
const shards={};
function shard(k){return shards[k]||(shards[k]=fetch("feeds/glossary/"+encodeURIComponent(k)+".json").then(r=>r.ok?r.json():{}).catch(()=>({})));}
let pop=null;
function close(){if(pop){pop.remove();pop=null;}}
async function show(el){
  close();const key=el.dataset.t,g=(await shard(key[0]))[key];if(!g)return;
  pop=document.createElement("div");pop.className="gpop";pop.setAttribute("role","dialog");pop.setAttribute("aria-label","Definition");
  const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  pop.innerHTML='<button type="button" class="gx" aria-label="Close definition">×</button><b>'+esc(g.t)+'</b>'+(g.p?'<span class="pr">'+esc(g.p)+'</span>':'')+'<p>'+esc(g.d)+'</p><button type="button" class="gl">Listen</button><span class="gsrc">Source: <a href="'+esc(g.u)+'" target="_blank" rel="noopener">NCI Dictionary of Cancer Terms</a></span>';
  document.body.append(pop);
  const r=el.getBoundingClientRect(),w=pop.offsetWidth;
  pop.style.left=Math.max(16,Math.min(scrollX+r.left,scrollX+document.documentElement.clientWidth-w-16))+"px";
  pop.style.top=(scrollY+r.bottom+8)+"px";
  pop.querySelector(".gx").addEventListener("click",close);
  pop.querySelector(".gl").addEventListener("click",()=>{if(window.speechSynthesis){speechSynthesis.cancel();speechSynthesis.speak(new SpeechSynthesisUtterance(g.t+". "+g.d));}});
  pop.querySelector(".gx").focus();
}
document.addEventListener("keydown",e=>{if((e.key==="Enter"||e.key===" ")&&e.target.classList&&e.target.classList.contains("term")){e.preventDefault();show(e.target);}});
document.addEventListener("click",e=>{const el=e.target.closest(".term");if(el){e.preventDefault();e.stopPropagation();show(el);return;}if(pop&&!e.target.closest(".gpop"))close();},true);
document.addEventListener("keydown",e=>{if(e.key==="Escape")close();const el=e.target.closest&&e.target.closest(".term");if(el&&(e.key==="Enter"||e.key===" ")){e.preventDefault();show(el);}});
fetch("feeds/_glossary_terms.json").then(r=>r.ok?r.json():[]).then(list=>{
  if(!list.length)return;TERMS=list;
  RX=new RegExp("\\b("+list.map(w=>w.replace(/[.*+?^${}()|[\]\\]/g,"\\$&").replace(/ /g,"\\s+")).join("|")+")\\b","gi");
  const m=document.querySelector(SEL);if(!m)return;mark(m);
  let tm=null;new MutationObserver(()=>{if(BUSY)return;clearTimeout(tm);tm=setTimeout(()=>{BUSY=true;mark(m);BUSY=false;},120);}).observe(m,{childList:true,subtree:true});
}).catch(()=>{});
}

;

{
const gl=document.getElementById("gpList"),nc=document.getElementById("nextConf");
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pd=d=>{const [y,m,dd]=d.split("-").map(Number);return new Date(y,m-1,dd);};
const t0=new Date(),today=t0.getFullYear()+"-"+String(t0.getMonth()+1).padStart(2,"0")+"-"+String(t0.getDate()).padStart(2,"0");
const days=d=>Math.round((pd(d)-pd(today))/864e5);
const fmt=d=>pd(d).toLocaleDateString("en-US",{month:"short",day:"numeric",year:"numeric"});
if(gl)fetch("feeds/_grants.json",{cache:"no-cache"}).then(r=>r.ok?r.json():Promise.reject()).then(f=>{
  const open=(f.items||[]).filter(g=>g.status==="posted"),soon=open.filter(g=>g.close&&g.close>=today);
  const n30=soon.filter(g=>days(g.close)<=30).length;
  document.getElementById("gpCount").textContent=open.length+" open now, "+n30+" closing in the next 30 days.";
  if(soon.length)gl.innerHTML=soon.slice(0,4).map(g=>'<li><a href="grants.html#g'+esc(g.id)+'">'+esc(g.title)+'</a><span><em>Closes '+fmt(g.close)+'</em> · '+days(g.close)+' days left · '+esc(g.agency)+'</span></li>').join("");
}).catch(()=>{});
const t5=document.getElementById("t5list");
if(t5)fetch("feeds/_top5.json",{cache:"no-cache"}).then(r=>r.ok?r.json():Promise.reject()).then(f=>{const it=f.items||[];if(!it.length)return;
  t5.innerHTML=it.map(x=>'<li><i>'+esc(x.label)+'</i><a href="'+esc(x.url)+'"'+(/^https?:/.test(x.url)?' target="_blank" rel="noopener"':'')+'>'+esc(x.title)+'</a>'+(x.type?'<span>Cancer type: <a href="diagnosis-'+encodeURIComponent(x.type.k)+'.html">'+esc(x.type.n)+'</a></span>':'')+'</li>').join("");
  document.getElementById("top5").hidden=false;}).catch(()=>{});
if(nc)fetch("data/conferences.json").then(r=>r.json()).then(cs=>{
  const n=cs.filter(c=>c.start&&c.end>=today).sort((a,b)=>a.start<b.start?-1:1)[0];
  if(n)nc.textContent="Next: "+n.n+", "+fmt(n.start)+(n.end!==n.start?" to "+fmt(n.end):"")+".";
}).catch(()=>{});
}

;

{

const $=id=>document.getElementById(id);
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pd=d=>{const [y,m,dd]=String(d).split("-").map(Number);return new Date(y,m-1,dd);};
const fmt=d=>pd(d).toLocaleDateString("en-US",{month:"short",day:"numeric",year:"numeric"});
const fmtL=d=>pd(d).toLocaleDateString("en-US",{month:"long",day:"numeric",year:"numeric"});
const T0=new Date(),TODAY=T0.getFullYear()+"-"+String(T0.getMonth()+1).padStart(2,"0")+"-"+String(T0.getDate()).padStart(2,"0");
const daysTo=d=>Math.round((pd(d)-pd(TODAY))/864e5);
const norm=s=>String(s||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase();
const say=t=>{const l=$("live");if(l){l.textContent="";setTimeout(()=>l.textContent=t,30);}};
$("alertClose")?.addEventListener("click",()=>{$("alert").hidden=true;});
const IOS=/iPad|iPhone|iPod/.test(navigator.userAgent)||(navigator.platform==="MacIntel"&&navigator.maxTouchPoints>1);
function saveFile(name,text,type){const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([text],{type}));a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),4000);}
async function copyText(t){try{await navigator.clipboard.writeText(t);return true;}catch(_){const ta=document.createElement("textarea");ta.value=t;ta.style.position="fixed";ta.style.opacity="0";document.body.appendChild(ta);ta.select();let ok=false;try{ok=document.execCommand("copy");}catch(_){}ta.remove();return ok;}}
/* calendar reminders */
const ie=s=>String(s||"").replace(/\\/g,"\\\\").replace(/;/g,"\\;").replace(/,/g,"\\,").replace(/\r?\n/g,"\\n");
const fold=l=>{const o=[];while(l.length>73){o.push(l.slice(0,73));l=" "+l.slice(73);}o.push(l);return o.join("\r\n");};
const ALARMS=[["-P7D","In one week"],["-P1D","Tomorrow"],["-PT20M","In 20 minutes"]];
function addToCalendar(ev){
  const d=x=>x.replace(/-/g,""),now=new Date().toISOString().replace(/[-:]/g,"").replace(/\.\d+Z$/,"Z");
  const L=["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//Enclave//Cancer Resources//EN","CALSCALE:GREGORIAN","METHOD:PUBLISH","BEGIN:VEVENT",
    "UID:"+ev.uid+"@enclave-cancer-types","DTSTAMP:"+now,"DTSTART:"+d(ev.start)+"T"+ev.t1+"00","DTEND:"+d(ev.end)+"T"+ev.t2+"00",
    "SUMMARY:"+ie(ev.title),"DESCRIPTION:"+ie(ev.desc),"URL:"+ev.url];
  if(ev.where)L.push("LOCATION:"+ie(ev.where));
  if(ev.rrule)L.push("RRULE:"+ev.rrule);
  for(const [a,lab] of (ev.alarms||ALARMS))L.push("BEGIN:VALARM","ACTION:DISPLAY","DESCRIPTION:"+ie(lab+": "+ev.title),"TRIGGER:"+a,"END:VALARM");
  L.push("END:VEVENT","END:VCALENDAR");
  const text=L.map(fold).join("\r\n")+"\r\n";
  if(IOS)location.href="data:text/calendar;charset=utf-8,"+encodeURIComponent(text);
  else saveFile((ev.file||"Enclave reminder").replace(/[^A-Za-z0-9 ._-]/g,"").slice(0,80)+".ics",text,"text/calendar");
  say("Calendar reminder made. Open it to add it to your calendar.");
}
/* letters */
const SIGK="enclaveSignature";
const getSig=()=>{try{return JSON.parse(localStorage.getItem(SIGK)||"{}")||{};}catch(_){return {};}};
const sigText=()=>{const s=getSig();return [s.name||"[Your name]",[s.title,s.inst].filter(Boolean).join(", ")||"[Title, institution]",s.email||"",s.phone||""].filter(Boolean).join("\n");};
const LET=[];
function letterButtons(L){const i=LET.push(L)-1;
  return '<button type="button" data-act="mail" data-i="'+i+'">'+(L.to?"Email "+esc(L.toLabel||"the contact"):"Write an email")+'</button>'+
    '<button type="button" data-act="outlook" data-i="'+i+'">Open in work email (Outlook)</button>'+
    '<button type="button" data-act="copy" data-i="'+i+'">Copy letter</button>';}
document.addEventListener("click",async e=>{
  const b=e.target.closest("button[data-act]");if(!b)return;const L=LET[+b.dataset.i];if(!L)return;
  const q="subject="+encodeURIComponent(L.subject)+"&body="+encodeURIComponent(L.body());
  if(b.dataset.act==="mail")location.href="mailto:"+(L.to||"")+"?"+q;
  else if(b.dataset.act==="outlook")window.open("https://outlook.office.com/mail/deeplink/compose?to="+encodeURIComponent(L.to||"")+"&"+q,"_blank","noopener");
  else if(b.dataset.act==="copy"){const ok=await copyText((L.to?"To: "+L.to+"\n":"")+"Subject: "+L.subject+"\n\n"+L.body());const o=b.textContent;b.textContent=ok?"Copied":"Copy failed";say(ok?"Letter copied.":"The letter could not be copied.");setTimeout(()=>b.textContent=o,2200);}
});
function sigBox(){const s=getSig();return '<details class="sigbox"><summary>Your letter signature (saved on this device only)</summary><div class="sg">'+
  [["name","Name"],["title","Title"],["inst","Institution"],["email","Work email"],["phone","Phone"]].map(([k,l])=>'<label>'+l+'<input type="text" data-sig="'+k+'" value="'+esc(s[k]||"")+'" autocomplete="off"></label>').join("")+
  '</div><p>These details stay in this browser and are added to the end of every letter. Nothing is sent to Enclave.</p><button type="button" id="sigSave">Save signature</button> <span class="ok" id="sigOk"></span></details>';}
document.addEventListener("click",e=>{if(e.target.id!=="sigSave")return;const s={};document.querySelectorAll("[data-sig]").forEach(i=>s[i.dataset.sig]=i.value.trim());
  try{localStorage.setItem(SIGK,JSON.stringify(s));$("sigOk").textContent="Saved";say("Signature saved.");}catch(_){$("sigOk").textContent="This browser does not allow saving";}});
/* My List, sharing and new-since-last-visit */
const LK="enclaveList";
const getList=()=>{try{const l=JSON.parse(localStorage.getItem(LK)||"{}");return {items:l.items||[],folders:l.folders||[]};}catch(_){return {items:[],folders:[]};}};
const putList=l=>{try{localStorage.setItem(LK,JSON.stringify(l));}catch(_){}const ml=$("myListLink");if(ml)ml.textContent="My List"+(l.items.length?" ("+l.items.length+")":"");};
const isSaved=id=>getList().items.some(x=>x.id===id);
const SAVE={},SHR=[];
function saveBtn(it){SAVE[it.id]=it;const on=isSaved(it.id);return '<button type="button" data-save="'+esc(it.id)+'" aria-pressed="'+on+'">'+(on?"Saved to My List":"Save")+'</button>';}
function shareBtn(t,u,src){const i=SHR.push({t,u,src})-1;return '<button type="button" data-share="'+i+'">Share</button>';}
document.addEventListener("click",async e=>{
  const sv=e.target.closest("[data-save]");
  if(sv){const id=sv.dataset.save,l=getList(),k=l.items.findIndex(x=>x.id===id);
    if(k>=0){l.items.splice(k,1);sv.textContent="Save";sv.setAttribute("aria-pressed","false");say("Removed from My List.");}
    else if(SAVE[id]){l.items.unshift(Object.assign({},SAVE[id],{saved:TODAY,folder:""}));sv.textContent="Saved to My List";sv.setAttribute("aria-pressed","true");say("Saved to My List.");}
    putList(l);return;}
  const sh=e.target.closest("[data-share]");
  if(sh){const x=SHR[+sh.dataset.share];if(!x)return;const text=x.t+(x.src?"\nSource: "+x.src:"");
    if(navigator.share){try{await navigator.share({title:x.t,text,url:x.u});return;}catch(err){if(err&&err.name==="AbortError")return;}}
    const host=sh.closest(".acts");let p=host.nextElementSibling;if(p&&p.classList.contains("shr")){p.remove();return;}
    p=document.createElement("div");p.className="shr acts";const body=text+"\n"+x.u;
    p.innerHTML='<a class="ab" href="mailto:?subject='+encodeURIComponent(x.t)+'&body='+encodeURIComponent(body)+'">Share by email</a><a class="ab" href="sms:?&body='+encodeURIComponent(body)+'">Share by text message</a><button type="button" data-copyurl="'+esc(x.u)+'">Copy link</button>';
    host.after(p);}
});
document.addEventListener("click",async e=>{const b=e.target.closest(".shr [data-copyurl]");if(!b)return;const ok=await copyText(b.dataset.copyurl);b.textContent=ok?"Copied":"Copy failed";});
function seenStore(page){const k="enclaveSeen:"+page;let prev=null;try{const v=localStorage.getItem(k);prev=v?new Set(JSON.parse(v)):null;}catch(_){}
  const cur=new Set(prev||[]);
  return {isNew:id=>!!prev&&!prev.has(id),add:ids=>{ids.forEach(i=>cur.add(i));try{localStorage.setItem(k,JSON.stringify([...cur].slice(-2000)));}catch(_){}}};}
const NEWTAG='<em class="newtag">New</em>';
const SRCN={paper:"PubMed",trial:"ClinicalTrials.gov",fda:"U.S. Food and Drug Administration",grant:"Grants.gov",funded:"NIH RePORTER"};
/* citations */
function citeText(i){const c=i.c,pm=String(i.id).replace(/^pmid:/,"");
  if(!c)return i.title.replace(/\.$/,"")+". "+(i.meta||"")+". PMID: "+pm+". "+i.url;
  const au=c.au&&c.au.length?c.au.join(", ")+(c.more?", et al":"")+". ":"",y=String(c.y||"").split(" ")[0];
  return au+i.title.replace(/\.$/,"")+". "+(c.j||"")+". "+y+(c.v?";"+c.v:"")+(c.i?"("+c.i+")":"")+(c.p?":"+c.p:"")+"."+(c.doi?" doi:"+c.doi+".":"")+" PMID: "+pm+".";}
function risText(i){const c=i.c||{},pm=String(i.id).replace(/^pmid:/,""),L=["TY  - JOUR"];
  (c.au||[]).forEach(a=>L.push("AU  - "+a));L.push("TI  - "+i.title);if(c.j)L.push("JO  - "+c.j);const y=String(c.y||"").split(" ")[0];if(y)L.push("PY  - "+y);
  if(c.v)L.push("VL  - "+c.v);if(c.i)L.push("IS  - "+c.i);if(c.p){const [sp,ep]=String(c.p).split("-");L.push("SP  - "+sp);if(ep)L.push("EP  - "+ep);}
  if(c.doi)L.push("DO  - "+c.doi);L.push("AN  - "+pm,"UR  - "+i.url,"ER  - ");return L.join("\r\n")+"\r\n";}
/* rows shared by the news feeds */
const STATUS_OPEN=["Recruiting"];
const isOpen=i=>i.st==="RECRUITING"&&!i.ageUnverified;
const TOPJ=new Set(["n engl j med","lancet","lancet oncol","lancet haematol","lancet child adolesc health","jama","jama oncol","jama pediatr","bmj","nature","science","cell","nat med","nat cancer","nat rev clin oncol","nat rev cancer","cancer cell","cancer discov","j clin oncol","ann oncol","blood","j natl cancer inst","clin cancer res","cancer res","leukemia","neuro oncol","acta neuropathol","sci transl med","ca cancer j clin","j hematol oncol","eur urol","j thorac oncol","gastroenterology","gut","haematologica","lancet gastroenterol hepatol","lancet respir med","nat genet","immunity","cancer"]);
const isTop=i=>i.kind==="paper"&&TOPJ.has(String((i.c||{}).j||"").replace(/\./g,"").trim().toLowerCase());
const freeUrl=i=>{const x=i.x||{};if(x.pmc&&(!x.emb||x.emb<=TODAY))return "https://pmc.ncbi.nlm.nih.gov/articles/"+x.pmc+"/";return x.oa||"";};
const isPre=i=>((i.x||{}).pt||[]).includes("Preprint");
const STUDY=[["Practice Guideline","Practice guideline"],["Guideline","Guideline"],["Meta-Analysis","Meta-analysis"],["Systematic Review","Systematic review"],["Randomized Controlled Trial","Randomized controlled trial"],["Clinical Trial, Phase III","Phase 3 trial"],["Clinical Trial, Phase II","Phase 2 trial"],["Clinical Trial, Phase I","Phase 1 trial"],["Clinical Trial","Clinical trial"],["Review","Review"],["Case Reports","Case report"]];
function ptags(i){if(i.kind!=="paper"||!i.x)return "";const pt=i.x.pt||[],t=[];
  if(pt.includes("Retracted Publication"))t.push('<em class="ptag warn">Retracted</em>');
  else if(pt.includes("Retraction of Publication"))t.push('<em class="ptag warn">Retraction notice</em>');
  else if(pt.includes("Expression of Concern"))t.push('<em class="ptag warn">Expression of concern</em>');
  if(pt.includes("Preprint"))t.push('<em class="ptag">Preprint · peer review unconfirmed</em>');
  else if(pt.some(p=>["Editorial","Comment","Letter","News"].includes(p)))t.push('<em class="ptag">Editorial or commentary</em>');
  else if(pt.includes("Published Erratum"))t.push('<em class="ptag">Correction notice</em>');
  else if(!pt.includes("Retracted Publication"))t.push('<em class="ptag">PubMed record</em>');
  const cn=(i.x.cn||[]).map(n=>n.t);
  if(!pt.includes("Retracted Publication")&&cn.includes("Expression of concern")&&!pt.includes("Expression of Concern"))t.push('<em class="ptag warn">Expression of concern</em>');
  if(cn.includes("Correction")&&!pt.includes("Published Erratum"))t.push('<em class="ptag">Correction published</em>');
  if(cn.includes("Updated version"))t.push('<em class="ptag">Updated version published</em>');
  const st=STUDY.find(([a])=>pt.includes(a));if(st)t.push('<em class="ptag">'+st[1]+'</em>');
  else if(i.x.ev&&i.x.ev.g&&!/^(?:Research article|Retracted publication|Retraction notice|Preprint|Commentary or letter)$/.test(i.x.ev.g))t.push('<em class="ptag" title="'+esc((i.x.ev.l||[]).join(" "))+'">'+esc(i.x.ev.g)+'</em>');
  if(isTop(i))t.push('<em class="ptag top">Top journal</em>');
  return '<p class="ptags">'+t.join("")+'</p>';}
function ftBtn(i){if(i.kind!=="paper")return "";const u=freeUrl(i),x=i.x||{};
  if(u)return '<a class="ab" href="'+esc(u)+'" target="_blank" rel="noopener">Read the full text</a>';
  if(x.pmc&&x.emb)return '<span class="dl">Full text opens '+fmt(x.emb)+'</span>';return "";}
function expRow(p){return '<li><b>'+esc(p.name)+'</b><span>'+esc(p.aff||"Affiliation not listed")+'</span><span>'+p.n+' papers in this sample'+(p.senior?', '+p.senior+' as last author':'')+'</span><div class="acts"><a class="ab" href="'+esc(p.url)+'" target="_blank" rel="noopener">Search PubMed by author name</a>'+(p.orcid?'<a class="ab" href="https://orcid.org/'+esc(p.orcid)+'" target="_blank" rel="noopener">ORCID profile</a>':'')+'</div></li>';}
function jumpFix(){const j=$("jump");if(!j)return;j.querySelectorAll("a").forEach(a=>{const t=document.querySelector(a.getAttribute("href"));a.hidden=!t||t.hidden;});}
function itemRow(i,idx,extra,nw){
  const head=i.kind==="paper"?"Research paper · Added to PubMed "+fmt(i.date):i.kind==="fda"?esc(i.label||"FDA notice")+(i.date?" · "+fmt(i.date):""):esc(i.label||"Trial update")+" · "+fmt(i.date);
  const src=SRCN[i.kind]||"";
  return '<div class="it" data-pt="'+esc(i.title)+'" data-pm="'+esc(head.replace(/&amp;/g,"&")+" | "+(i.meta||""))+'" data-pu="'+esc(i.url)+'"><a href="'+esc(i.url)+'" target="_blank" rel="noopener"><i>'+(nw?NEWTAG:"")+head+'</i><b>'+esc(i.title)+'</b><span>'+esc(i.kind==="fda"?"Open the original FDA notice for the exact indication, age limits and restrictions.":(i.meta||""))+'</span>'+(extra||"")+'</a>'+
    ptags(i)+'<div class="acts">'+ftBtn(i)+saveBtn({id:i.id,kind:i.kind,title:i.title,url:i.url,meta:i.kind==="fda"?"":(i.meta||""),date:i.date||"",src})+shareBtn(i.title,i.url,src)+
    (i.kind==="paper"?'<button type="button" data-cite="'+idx+'" aria-expanded="false">Cite</button>':'')+'</div>'+(i.kind==="paper"?'<div class="cite" id="cite'+idx+'" hidden></div>':'')+'</div>';}
function bindCite(getItem){document.addEventListener("click",async e=>{
  const b=e.target.closest("[data-cite]");
  if(b){const i=getItem(+b.dataset.cite),box=$("cite"+b.dataset.cite);if(!i||!box)return;
    if(!box.hidden){box.hidden=true;b.setAttribute("aria-expanded","false");return;}
    box.innerHTML='<p>'+esc(citeText(i))+'</p><div class="acts" style="padding:0"><button type="button" data-cc="'+b.dataset.cite+'">Copy citation</button><button type="button" data-ris="'+b.dataset.cite+'">Download for EndNote or Zotero (.ris)</button></div>';
    box.hidden=false;b.setAttribute("aria-expanded","true");return;}
  const c=e.target.closest("[data-cc]");if(c){const ok=await copyText(citeText(getItem(+c.dataset.cc)));c.textContent=ok?"Copied":"Copy failed";say(ok?"Citation copied.":"The citation could not be copied.");return;}
  const r=e.target.closest("[data-ris]");if(r){const i=getItem(+r.dataset.ris);saveFile("Enclave citation PMID "+String(i.id).replace(/^pmid:/,"")+".ris",risText(i),"application/x-research-info-systems");say("Citation file saved.");}
});}
/* print and PDF of the rows on the page */
const pb=$("printBtn"),pm=$("printMenu");
if(pb){$("printNote").textContent="The PDF lists the updates shown on this page.";
  pb.addEventListener("click",()=>{pm.hidden=!pm.hidden;pb.setAttribute("aria-expanded",!pm.hidden);});
  document.addEventListener("click",e=>{if(!e.target.closest(".pwrap")){pm.hidden=true;pb.setAttribute("aria-expanded","false");}});
  $("printNow").addEventListener("click",()=>{pm.hidden=true;window.print();});
  const loadPdf=()=>window.jspdf?Promise.resolve():new Promise((res,rej)=>{const s=document.createElement("script");s.src="https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js";s.onload=res;s.onerror=rej;document.head.appendChild(s);});
  $("savePdf").addEventListener("click",async()=>{const st=$("pdfStatus");st.textContent="Making the PDF…";
    try{await loadPdf();const {jsPDF}=window.jspdf,doc=new jsPDF({unit:"pt",format:"letter"});const M=54,W=612-2*M,B=742;let y=M+6;
      const rows=[...document.querySelectorAll("main [data-pt]")].filter(r=>r.offsetParent!==null);
      const title=$("pageh1").textContent;
      doc.setFont("helvetica","bold");doc.setFontSize(22);doc.setTextColor(99,103,107);doc.text("Enclave",M,y);
      doc.setFont("helvetica","normal");doc.setFontSize(12);doc.text("Cancer Resources",M,y+16);y+=48;
      doc.setTextColor(77,77,79);doc.setFontSize(20);const tl=doc.splitTextToSize(title,W);doc.text(tl,M,y);y+=tl.length*22;
      doc.setFontSize(10);doc.text(rows.length+" items · "+new Date().toLocaleDateString("en-US",{month:"long",day:"numeric",year:"numeric"}),M,y);
      y+=10;doc.setDrawColor(255,163,0);doc.setLineWidth(3);doc.line(M,y,M+120,y);y+=26;
      for(const r of rows){const t=doc.splitTextToSize(r.dataset.pt,W),mm=doc.splitTextToSize(r.dataset.pm||"",W).slice(0,3),h=t.length*15+mm.length*12+22;if(y+h>B){doc.addPage();y=M+10;}
        doc.setFontSize(12);doc.setTextColor(0,98,155);t.forEach((ln,j)=>r.dataset.pu?doc.textWithLink(ln,M,y+j*15,{url:r.dataset.pu}):doc.text(ln,M,y+j*15));y+=t.length*15;
        doc.setFontSize(9);doc.setTextColor(80,83,87);mm.forEach((ln,j)=>doc.text(ln,M,y+j*12));y+=mm.length*12+22;}
      const n=doc.getNumberOfPages();for(let p=1;p<=n;p++){doc.setPage(p);doc.setFontSize(8.5);doc.setTextColor(99,103,107);doc.text("Enclave · Information only. Not medical advice.",M,768);doc.text("Page "+p+" of "+n,612-M,768,{align:"right"});}
      const a=document.createElement("a");a.href=URL.createObjectURL(doc.output("blob"));a.download="Enclave "+title.replace(/[^A-Za-z0-9 .-]/g,"")+".pdf";document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),4000);
      st.textContent="PDF ready.";}catch(e){st.textContent="The PDF was not saved.";}});
}

function rssItem(path,label){const u=new URL(path,"https://enclavecancer.com/").href;
  return '<li><b>'+label+'</b>Add this address to a news reader such as Feedly, Inoreader or NetNewsWire, and new items show up there every day. <code>'+esc(u)+'</code> <span class="acts" style="display:inline-flex;padding:0"><button type="button" data-copyurl="'+esc(u)+'">Copy feed address</button></span></li>';}
document.addEventListener("click",async e=>{const b=e.target.closest("[data-copyurl]");if(!b)return;const ok=await copyText(b.dataset.copyurl);b.textContent=ok?"Copied":"Copy failed";say(ok?"Feed address copied.":"The address could not be copied.");});

const AGES={adult:"Adult",older_adult:"Older adult",pediatric:"Pediatric",young_adult:"Young adult"};
const k=document.documentElement.dataset.diagnosis||new URLSearchParams(location.search).get("t")||"";
let T=null,items=[],shown=15,SEEN=null;
const pOK=i=>{const tj=$("ftop").checked,ff=$("ffree").checked,np=$("fnopre").checked;return (!(tj||ff)||i.kind==="paper")&&(i.kind!=="paper"||((!tj||isTop(i))&&(!ff||freeUrl(i))&&(!np||!isPre(i))));};
function list(){const kind=$("fkind").value,op=$("fopen").checked,co=$("fcountry").value,st=$("fstate").value;
  return items.filter(i=>(kind==="all"||i.kind===kind)&&pOK(i)&&(i.kind!=="trial"||((!op||isOpen(i))&&(!co||(i.loc||[]).some(l=>l.split("|")[0]===co))&&(!st||(i.loc||[]).includes("United States|"+st))))&&(!(op||co||st)||i.kind==="trial"));}
function draw(){
  if($("fkind").value==="paper"){$("fopen").checked=false;$("fcountry").value="";$("fstate").value="";$("fstateL").hidden=true;}
  const trialsOnly=$("fkind").value==="trial"||$("fopen").checked||!!$("fcountry").value;
  if(trialsOnly){$("ftop").checked=false;$("ffree").checked=false;$("fnopre").checked=false;}
  const l=list(),kind=$("fkind").value;$("tfil").hidden=kind==="paper";$("pfil").hidden=trialsOnly;
  $("feed").innerHTML=l.length?l.slice(0,shown).map((i,n)=>itemRow(i,items.indexOf(i),"",SEEN&&SEEN.isNew(i.id))).join(""):'<p class="empty">No updates match these filters in the latest daily check.</p>';
  $("more").hidden=shown>=l.length;}
bindCite(n=>items[n]);
function fillLoc(){const cs=new Set(),ss=new Set();items.forEach(i=>(i.loc||[]).forEach(l=>{const [c,s]=l.split("|");cs.add(c);if(c==="United States"&&s)ss.add(s);}));
  $("fcountry").innerHTML='<option value="">Any country</option>'+[...cs].sort().map(c=>'<option>'+esc(c)+'</option>').join("");
  $("fstate").innerHTML='<option value="">Any state</option>'+[...ss].sort().map(c=>'<option>'+esc(c)+'</option>').join("");}
$("fcountry").addEventListener("change",()=>{$("fstateL").hidden=$("fcountry").value!=="United States";if($("fstateL").hidden)$("fstate").value="";shown=15;draw();});
["fkind","fopen","fstate","ftop","ffree","fnopre"].forEach(id=>$(id).addEventListener("change",()=>{shown=15;draw();}));
$("moreBtn").addEventListener("click",()=>{shown+=15;draw();});
function para(x){return x.startsWith("• ")?'<li>'+esc(x.slice(2))+'</li>':'<p>'+esc(x)+'</p>';}
function paras(a){let h="",inl=false;a.forEach(x=>{const li=x.startsWith("• ");if(li&&!inl){h+='<ul class="blist">';inl=true;}if(!li&&inl){h+="</ul>";inl=false;}h+=para(x);});return h+(inl?"</ul>":"");}
fetch("data/types.json").then(r=>r.json()).then(types=>{
  T=types.find(t=>t.k===k);
  if(!T){$("pageh1").textContent="Cancer type not found";$("feed").innerHTML='<p class="empty">Choose a cancer type from the <a href="index.html#types">A to Z list</a>.</p>';$("info").hidden=true;$("patient").hidden=true;$("pro").hidden=true;return;}
  document.title=T.n+" | Enclave";$("pageh1").textContent=T.n;
  const permanentURL="https://enclavecancer.com/diagnosis-"+encodeURIComponent(T.k)+".html";
  $("emailDiagnosis").href="mailto:?subject="+encodeURIComponent(document.title)+"&body="+encodeURIComponent(permanentURL);
  $("tacts").insertAdjacentHTML("beforeend",shareBtn(T.n,permanentURL,"Enclave"));
  $("trialLive").href="finder.html?t="+encodeURIComponent(T.k);
  $("tages").textContent="Age groups: "+T.a.filter(a=>a==="adult"||a==="pediatric").map(a=>AGES[a]).join(", ");
  $("info").href=T.info.url;$("info").textContent=T.info.label;$("info").target="_blank";$("info").rel="noopener";
  const base=T.n.replace(/\s*\([^)]*\)/g,"").replace(/^(Rare |Relapsed )?Childhood /,"").trim().toLowerCase();
  fetch("feeds/glossary/"+encodeURIComponent(base[0])+".json").then(r=>r.ok?r.json():{}).then(g=>{const d=g[base];
    if(d)$("pdef").innerHTML='<p><b>'+esc(d.t.charAt(0).toUpperCase()+d.t.slice(1))+':</b> '+esc(d.d)+' <span class="tnote">(<a href="'+esc(d.u)+'" target="_blank" rel="noopener">NCI Dictionary of Cancer Terms</a>)</span></p>';}).catch(()=>{});
  const pdq=fetch("feeds/_pdq.json",{cache:"no-cache"}).then(r=>r.ok?r.json():{types:{}}).catch(()=>({types:{}})).then(p=>p.v===4?(p.types||{})[T.k]||[]:[]);
  fetch("feeds/patient/"+encodeURIComponent(T.k)+".json",{cache:"no-cache"}).then(r=>r.ok?r.json():{}).catch(()=>({})).then(async p=>{
    if(p.v!==4||p.type!==T.n)p={};
    const m=p.mlp,P=await pdq,src=[];
    const ext=(u,t)=>'<a href="'+esc(u)+'" target="_blank" rel="noopener">'+esc(t)+'</a>';
    const isQ=x=>!x.startsWith("• ")&&x.length<90&&/\?$/.test(x);
    const split=a=>a.flatMap(x=>{const q=x.match(/^([^?•]{5,90}\?)(?=[A-Z0-9“"(])(.+)$/);return q?[q[1],q[2]]:[x];});
    const body=a0=>{const a=split(a0);let h="",inl=false;a.forEach(x=>{const li=x.startsWith("• ");if(li&&!inl){h+='<ul class="blist">';inl=true;}if(!li&&inl){h+="</ul>";inl=false;}h+=isQ(x)?'<h3 class="psub">'+esc(x)+'</h3>':para(x);});return h+(inl?"</ul>":"");};
    const exact=!!m;
    const gen=p.gen&&p.gen.paras&&p.gen.paras.length?p.gen:null;
    const mlpHtml=()=>body(m.summary);
    if(p.description){
      const source=(p.links||[])[0]||{u:P[0]?.patient,src:"National Cancer Institute"};
      $("psum").innerHTML=para(p.description)+(source.u?'<p class="tnote">'+ext(source.u,source.src)+'</p>':'');
    }else if(gen&&!exact){
      $("psum").innerHTML=body(gen.paras);src.push("MedlinePlus Genetics, National Library of Medicine ("+gen.title+")");
      if(m&&m.summary&&m.summary.length){$("pgen").innerHTML='<h3 class="psub">Related Topic: '+esc(m.title)+'</h3>'+body(m.summary);src.push("MedlinePlus, National Library of Medicine ("+m.title+")");}
    }else if(m&&m.summary&&m.summary.length){
      $("psum").innerHTML=mlpHtml();src.push("MedlinePlus, National Library of Medicine ("+m.title+")");
    }else $("psum").innerHTML="";
    if(p.pdq&&p.pdq.secs&&p.pdq.secs.length&&P.some(x=>!x.related&&x.patient===p.pdq.url)){
      const adapted=p.pdq.paraphrased===true;
      $("pkp").innerHTML='<h3 class="psub">'+(adapted?'Key points based on the NCI patient guide':'Key Points from the National Cancer Institute')+'</h3><p>'+(adapted?'Enclave summary of ':'From the patient summary ')+ext(p.pdq.url,p.pdq.t)+'</p>'+
        p.pdq.secs.map(s=>(s.h?'<h4 class="psub2">'+esc(s.h)+'</h4>':'')+'<ul class="blist">'+s.pts.map(x=>'<li>'+esc(x)+'</li>').join("")+'</ul>').join("");
      src.push(adapted?"Enclave summary based on the National Cancer Institute patient guide":"National Cancer Institute PDQ patient summary");
    }
    if(!$("psum").innerHTML&&!$("pkp").innerHTML&&!$("pgen").innerHTML)$("psum").innerHTML='<p>Additional patient resources are listed below. Check the diagnosis and age range on each source page.</p>';
    const LL=[];
    P.forEach(x=>LL.push('<li>'+ext(x.patient,x.t)+' <span class="tnote">National Cancer Institute'+(x.related?' · related topic':'')+'</span></li>'));
    if(m&&m.url)LL.push('<li>'+ext(m.url,m.title)+' <span class="tnote">MedlinePlus, National Library of Medicine</span></li>');
    if(p.gen&&p.gen.url)LL.push('<li>'+ext(p.gen.url,p.gen.title)+' <span class="tnote">MedlinePlus Genetics</span></li>');
    (p.links||[]).forEach(x=>LL.push('<li>'+ext(x.u,x.title)+' <span class="tnote">'+esc(x.src)+'</span></li>'));
    if(T.info&&T.info.url&&!LL.some(x=>x.includes(T.info.url)))LL.push('<li>'+ext(T.info.url,T.info.label)+'</li>');
    LL.push('<li><a href="finder.html?t='+encodeURIComponent(T.k)+'">Find a clinical trial for '+esc(T.n)+' near you</a></li>');
    LL.push('<li><a href="centers.html">Find a cancer center near you</a></li>');
    LL.push('<li><a href="#questions">Questions to ask your doctor</a></li>');
    LL.push('<li><a href="drugs.html">Look up a cancer drug and its side effects</a></li>');
    $("plearn").innerHTML=LL.join("");
    $("psrc").textContent=src.length?"Sources: "+src.join("; ")+". Information only, not medical advice.":"";
    const L=[];
    if(p.professional)L.push('<li><b>NCI professional reference</b>'+ext(p.professional.url,p.professional.title)+'</li>');
    P.forEach(x=>{if(x.hp)L.push('<li><b>NCI professional reference'+(x.related?' · related topic':'')+'</b><a href="'+esc(x.hp)+'" target="_blank" rel="noopener">'+esc(x.t)+', health professional version</a></li>');});
    L.push('<li><b>Research grants</b><a href="grants.html?t='+encodeURIComponent(T.k)+'">Research funding notices matching '+esc(T.n)+'</a></li>');
    L.push('<li><b>Meetings</b><a href="conferences.html">Conference Calendar with abstract deadlines and reminders</a></li>');
    L.push(rssItem("feeds/rss/"+T.k+".xml","Follow "+esc(T.n)+" in a news reader"));
    L.push('<li><b>Contacts</b><a href="clinicians.html">Cancer research institutions and drug company research programs</a></li>');
    $("plinks").innerHTML=L.join("");
  });
  if(location.hash==="#patient")setTimeout(()=>$("patient").scrollIntoView(),300);
  return fetch("feeds/"+encodeURIComponent(T.k)+".json",{cache:"no-cache"}).then(r=>{if(!r.ok)throw 0;return r.json();}).then(f=>{
    items=(f.items||[]).filter(i=>i.kind!=="trial"||!T.ped||i.ageUnverified===true||i.ageGroups?.includes("CHILD")).sort((a,b)=>a.date<b.date?1:a.date>b.date?-1:0);fillLoc();SEEN=seenStore("type:"+T.k);setTimeout(()=>SEEN.add(items.map(x=>x.id)),1500);
    if(f.updated){$("fupd").textContent="Updated daily, newest first. Last checked "+new Date(f.updated).toLocaleDateString("en-US",{month:"long",day:"numeric",year:"numeric"})+"."+(items.length?" Newest record dated "+fmt(items[0].date)+".":"");}
    draw();
  }).catch(()=>{$("feed").innerHTML='<p class="empty">The first daily update for this cancer type has not run yet. Check back shortly.</p>';});
}).catch(()=>{$("feed").innerHTML='<p class="empty">Updates could not be loaded.</p>';});
const FK="enclaveFollow",getF=()=>{try{return JSON.parse(localStorage.getItem(FK)||"[]");}catch(_){return [];}};
function fset(){const on=getF().includes(k);$("followBtn").textContent=on?"Following this cancer type":"Follow this cancer type";$("followBtn").setAttribute("aria-pressed",on);}
$("followBtn").addEventListener("click",()=>{let f=getF();f=f.includes(k)?f.filter(x=>x!==k):f.concat(k);try{localStorage.setItem(FK,JSON.stringify(f));}catch(_){}fset();say(f.includes(k)?"Following. New items show up in My List under This Week.":"No longer following.");});fset();
function fdaMatch(T,it){return Array.isArray(it.topics)&&it.topics.includes(T.k)&&String(it.url).startsWith("https://www.fda.gov/drugs/");}
const money=v=>{const n=+v;return n>0?"$"+n.toLocaleString("en-US"):"";};
function fundRow(p){const meta=[p.pis.join(", "),p.org+(p.city?", "+p.city:"")+(p.state?", "+p.state:""),p.ic].filter(Boolean).join(" · ");
  return '<div class="it" data-pt="'+esc(p.title)+'" data-pm="'+esc(meta)+'" data-pu="'+esc(p.url)+'"><a href="'+esc(p.url)+'" target="_blank" rel="noopener"><i>Fiscal year '+esc(p.fy)+(money(p.amount)?" · "+money(p.amount):"")+' · '+esc(p.num)+'</i><b>'+esc(p.title)+'</b><span>'+esc(meta)+'</span></a><div class="acts">'+saveBtn({id:"nih:"+p.id,kind:"funded",title:p.title,url:p.url,meta,date:"",src:"NIH RePORTER"})+shareBtn(p.title,p.url,"NIH RePORTER")+'</div></div>';}
const waitT=setInterval(()=>{if(!T)return;clearInterval(waitT);
  $("fundall").href="funded.html?t="+encodeURIComponent(T.k);
  fetch("feeds/_fda.json",{cache:"no-cache"}).then(r=>r.ok?r.json():{items:[]}).catch(()=>({items:[]})).then(f=>{const m=(f.items||[]).filter(x=>fdaMatch(T,x)).slice(0,5);
    if(m.length){$("fdabox").hidden=false;$("fdalist").innerHTML=m.map((x,n)=>itemRow(x,9000+n)).join("");}});
  fetch("feeds/funded/"+encodeURIComponent(T.k)+".json",{cache:"no-cache"}).then(r=>r.ok?r.json():{items:[]}).catch(()=>({items:[]})).then(f=>{const m=window.EnclaveResearch?.projects(T,f).slice(0,5)||[];
    if(m.length){$("fundbox").hidden=false;$("fundlist").innerHTML=m.map(fundRow).join("");}});
  fetch("feeds/_seer.json",{cache:"no-cache"}).then(r=>r.ok?r.json():{types:{}}).catch(()=>({types:{}})).then(f=>{
    const s=(f.types||{})[T.k],child=T.a.includes("pediatric")&&!T.a.includes("adult");
    if(f.v!==5||!s||s.ages!==(child?"0–19":"all")||!/^https:\/\/seer\.cancer\.gov\/statfacts\/html\/[a-z0-9]+\.html$/.test(s.url))return jumpFix();
    const allPage=T.k==="acute-lymphoblastic-leukemia-all";
    const age=child?"Ages 0–19":"All ages, including children";
    $("knh").textContent="Key Numbers";
    $("knscope").textContent=(s.broader?"Broader group · ":"")+"U.S. "+s.name+(child?"":" · "+age);
    $("knnote").textContent=allPage?"These figures pool children and adults. Adult-specific survival is unavailable in this table.":
      s.broader?"SEER combines multiple diagnoses in this group. The figures describe the group as a whole.":"";
    $("knnote").hidden=!$("knnote").textContent;
    const tiles=[];
    if(!child){
      if(s.new)tiles.push([s.new[1],"Estimated new U.S. cases in "+s.new[0]]);
      if(s.deaths)tiles.push([s.deaths[1],"Estimated U.S. deaths in "+s.deaths[0]]);
      if(s.survival&&s.surv&&s.surv[1]&&!allPage)tiles.push([s.surv[0],"Five-year relative survival for "+s.name+" · "+(s.broader?"broader group, ":"")+"all ages, "+s.surv[1]]);
      if(s.median)tiles.push([s.median,"Median age at diagnosis"]);
      if(s.pnew)tiles.push([s.pnew,"Share of all new U.S. cancer cases"+(s.new?" in "+s.new[0]:"")]);
    }
    if(s.rate&&s.rate[2])tiles.push([s.rate[0],"New cases per 100,000 "+s.rate[1]+" per year · age-adjusted, "+s.rate[2]]);
    if(!tiles.length)return jumpFix();
    $("knlist").innerHTML=tiles.map(([v,l])=>'<div><b>'+esc(v)+'</b><span>'+esc(l)+'</span></div>').join("")+(!child&&s.common?'<div><b style="font-size:19px;line-height:26px">'+esc(s.common.charAt(0).toUpperCase()+s.common.slice(1))+'</b><span>Age group diagnosed most often</span></div>':"");
    $("knsrc").innerHTML='Source · <a href="'+esc(s.url)+'" target="_blank" rel="noopener">NCI SEER Cancer Stat Facts, '+esc(s.name)+'</a>. Individual outcomes can differ.';
    $("keynums").hidden=false;jumpFix();});
  fetch("feeds/experts/"+encodeURIComponent(T.k)+".json",{cache:"no-cache"}).then(r=>r.ok?r.json():{items:[]}).catch(()=>({items:[]})).then(f=>{const m=window.EnclaveResearch?.authors(T,f).slice(0,8)||[];
    if(m.length){$("exnote").textContent=EnclaveResearch.note(f);
      $("exlist").innerHTML=m.map(expRow).join("");$("exall").href="experts.html?t="+encodeURIComponent(T.k);$("expbox").hidden=false;}jumpFix();});
},200);

const QK="enclaveQuestions";
const getQ=()=>{try{const q=JSON.parse(localStorage.getItem(QK)||"{}");return {qs:q.qs||[],ans:q.ans||{}};}catch(_){return {qs:[],ans:{}};}};
const putQ=q=>{try{localStorage.setItem(QK,JSON.stringify(q));}catch(_){}};
function drawQ(){const q=getQ();$("qempty").hidden=q.qs.length>0;
  $("qlist").innerHTML=q.qs.map((t,i)=>'<li><span class="qt">'+esc(t)+'</span><textarea data-qa="'+i+'" aria-label="Doctor&#39;s answer" placeholder="Doctor&#39;s answer">'+esc(q.ans[t]||"")+'</textarea><div class="qans"></div><button type="button" class="qx" data-qx="'+i+'">Remove</button></li>').join("");
  document.querySelectorAll("#qgroups input[type=checkbox]").forEach(c=>c.checked=q.qs.includes(c.value));}
fetch("feeds/_questions.json",{cache:"no-cache"}).then(r=>r.ok?r.json():Promise.reject()).catch(()=>fetch("data/questions.json").then(r=>r.json())).then(d=>{
  $("qgroups").innerHTML=d.groups.map((g,gi)=>'<details class="qgrp"'+(gi===0?" open":"")+'><summary>Questions '+esc(g.g.charAt(0).toLowerCase()+g.g.slice(1))+'</summary><ul>'+g.q.map(t=>'<li><label><input type="checkbox" value="'+esc(t)+'"><span>'+esc(t)+'</span></label></li>').join("")+'</ul></details>').join("");
  $("qsrc").innerHTML="Questions from the National Cancer Institute: "+d.groups.map(g=>'<a href="'+esc(g.url)+'" target="_blank" rel="noopener">'+esc(g.src)+'</a>').join(", ")+". Originally published by the National Cancer Institute.";
  drawQ();}).catch(()=>{$("qgroups").innerHTML='<p>Questions could not be loaded.</p>';});
document.addEventListener("change",e=>{const c=e.target.closest("#qgroups input[type=checkbox]");if(!c)return;const q=getQ();
  if(c.checked&&!q.qs.includes(c.value)){q.qs.push(c.value);say("Added to your questions.");}else if(!c.checked){q.qs=q.qs.filter(x=>x!==c.value);}putQ(q);drawQ();});
document.addEventListener("input",e=>{const a=e.target.closest("[data-qa]");if(!a)return;const q=getQ(),t=q.qs[+a.dataset.qa];if(t){q.ans[t]=a.value;putQ(q);}});
document.addEventListener("click",e=>{const x=e.target.closest("[data-qx]");if(!x)return;const q=getQ();const t=q.qs.splice(+x.dataset.qx,1)[0];delete q.ans[t];putQ(q);drawQ();});
$("qadd").addEventListener("click",()=>{const v=$("qown").value.trim();if(!v)return;const q=getQ();if(!q.qs.includes(v))q.qs.push(v);putQ(q);$("qown").value="";drawQ();say("Added to your questions.");});
$("qown").addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();$("qadd").click();}});
$("qclear").addEventListener("click",()=>{putQ({qs:[],ans:{}});drawQ();});
const qText=()=>{const lis=[...document.querySelectorAll("#qlist li")];return $("qsheet").querySelector("h3").innerText+"\n\n"+lis.map((li,i)=>(i+1)+". "+li.querySelector(".qt").innerText+"\n   "+(li.querySelector("textarea").value.trim()||"Answer: ________________________________")).join("\n\n")+"\n\n"+$("qsrc").innerText;};
$("qsave").addEventListener("click",async()=>{if(!getQ().qs.length){say("Pick some questions first.");return;}const t=qText();
  if(navigator.share){try{await navigator.share({title:"Questions for my doctor",text:t});return;}catch(err){if(err&&err.name==="AbortError")return;}}
  saveFile("Questions for my doctor.txt",t,"text/plain;charset=utf-8");say("Your questions were saved as a file.");});
$("qprint").addEventListener("click",()=>{document.querySelectorAll("#qlist li").forEach(li=>{li.querySelector(".qans").textContent=li.querySelector("textarea").value;});document.body.classList.add("printq");window.print();setTimeout(()=>document.body.classList.remove("printq"),500);});

}
