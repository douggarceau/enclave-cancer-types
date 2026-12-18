/* Shared display policy for NIH RePORTER, grants and PubMed author samples.
   Treat existing unscoped caches as candidates, never as proof of eligibility. */
(() => {
  "use strict";
  const child = /\b(?:child(?:ren|hood)?|p(?:a)?ediatric(?:s)?|adolescen\w*|infants?|newborns?|neonat\w*|juvenile|teens?|youth)\b/i;
  const adult = /\b(?:adults?|elderly|geriatric)\b/i;
  const childTopic = t => t.a.includes("pediatric") && !t.a.includes("adult");
  const text = v => String(v || "").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase()
    .replace(/['’]s\b/g, "").replace(/[^a-z0-9]+/g, " ").replace(/\btumour/g, "tumor").trim();
  function conflict(t,s) {
    if (/^(?:childhood-)?hodgkin-lymphoma$/.test(t.k) && /\b(?:non *hodgkin|nhl)\b/.test(s)) return true;
    if (t.k === "small-cell-lung-cancer" && /\b(?:non *small cell|nsclc)\b/.test(s)) return true;
    return false;
  }
  function mention(t,raw,ageInAbstract=false) {
    const s=text(raw);
    if (conflict(t,s)) return false;
    if (childTopic(t) && (adult.test(s) || !(ageInAbstract || child.test(s)))) return false;
    if (!t.a.includes("pediatric") && child.test(s) && !adult.test(s)) return false;
    return t.q.some(term => {
      const w=text(term);
      return w && new RegExp("\\b"+w.replace(/s$/,"")+"s?\\b").test(s);
    });
  }
  function grant(t,g) {
    return mention(t,[g.title,g.desc].join(" "));
  }
  function fiscal(d = new Date()) {
    // NIH fiscal years begin October 1, U.S. Eastern time.
    const parts=new Intl.DateTimeFormat("en-US",{timeZone:"America/New_York",year:"numeric",month:"numeric"}).formatToParts(d);
    const value=k=>Number(parts.find(v=>v.type===k).value);
    return value("year")+(value("month")>=10 ? 1 : 0);
  }
  function projects(t,f,year=fiscal()) {
    if(!t || f.type!==t.n) return [];
    const found=new Map();
    const rows=(f.items || []).filter(p=>[year,year-1].includes(Number(p.fy)) && p.title && p.id &&
      mention(t,p.title,f.v>=3 && p.pediatricAbstract===true));
    // Prefer the latest fiscal year for each project, then the larger award.
    rows.sort((a,b)=>b.fy-a.fy || (+b.amount||0)-(+a.amount||0));
    for(const p of rows) {
      const key=(p.num||"").replace(/^\d/,"").replace(/-.*$/,"") || String(p.id);
      if (!found.has(key)) found.set(key,p);
    }
    return [...found.values()].sort((a,b)=>(+b.amount||0)-(+a.amount||0) || b.fy-a.fy || a.title.localeCompare(b.title)).slice(0,25);
  }
  function validORCID(id) {
    if(!/^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$/.test(id)) return false;
    const s=id.replace(/-/g,"");
    let total=0;
    for (const n of s.slice(0,15)) total=(total+Number(n))*2;
    const check=(12-total%11)%11;
    return s[15]===(check===10?"X":String(check));
  }
  function authors(t,f) {
    if (!t || f.type!==t.n) return [];
    // Older searches included opposite subtypes for these specific terms.
    if (f.v<3 && /^(?:(?:childhood-)?hodgkin-lymphoma|small-cell-lung-cancer)$/.test(t.k)) return [];
    return (f.items || []).filter(p=>{
      if (!p.name || !Number.isInteger(p.n) || p.n<2 || p.n>f.papers) return false;
      try{
        const u=new URL(p.url);
        if(u.origin!=="https://pubmed.ncbi.nlm.nih.gov")return false;
        const term=u.searchParams.get("term") || "";
        return !childTopic(t) || /(?:pediatric|child\*)\[tiab\]/i.test(term);
      }catch(_){return false;}
    }).map(p=>({...p,orcid:validORCID(p.orcid)?p.orcid:""}));
  }
  function note(f) {
    const n=Number(f.papers)||0,total=Number(f.total)||n;
    return "Author counts use "+n.toLocaleString("en-US")+" of "+total.toLocaleString("en-US")+
      " matching PubMed records from the past three years, selected by relevance.";
  }
  window.EnclaveResearch={projects,authors,note,validORCID,fiscal,grant,child,childTopic};
})();
