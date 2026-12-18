/* Directory discovery only. Never use these aliases for trial eligibility or treatment matching. */
"use strict";
(() => {
  const aliases = {
    "childhood-diffuse-intrinsic-pontine-glioma":"dipg",
    "childhood-glioblastoma-multiforme":"gbm",
    "childhood-atypical-teratoid-rhabdoid-tumor-atrt":"atrt",
    "childhood-diffuse-large-b-cell-lymphoma":"dlbcl",
    "childhood-anaplastic-large-cell-lymphoma":"alcl",
    "childhood-low-grade-gliomas":"lgg plgg",
    "childhood-wilms-tumor":"nephroblastoma",
    "childhood-dysembryoplastic-neuroepithelial-tumor":"dnet",
    "childhood-non-hodgkin-lymphoma-nhl":"nhl",
    "rare-childhood-non-hodgkin-lymphomas":"nhl",
    "non-hodgkin-lymphoma":"nhl",
    "childhood-hodgkin-lymphoma":"hl",
    "hodgkin-lymphoma":"hl",
    "small-cell-lung-cancer":"sclc",
    "non-small-cell-lung-cancer":"nsclc",
    "colon-cancer":"colorectal",
    "rectal-cancer":"colorectal",
    "kidney-cancer":"renal cancer",
    "childhood-hepatocellular-carcinoma":"hcc",
    "mouth-oral-cavity-cancer":"oral cancer",
    "stomach-gastric-cancer":"stomach cancer"
  };
  const clean = s => String(s||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase()
    .replace(/['’]s\b/g,"").replace(/\bat[\s/.-]*rt\b/g,"atrt")
    .replace(/\bnon[- ]?(small|hodgkin)/g,"non $1")
    .replace(/\bneuro[ -]?oncology\b/g,"neurooncology")
    .replace(/tumour/g,"tumor").replace(/leukaemia/g,"leukemia").replace(/haemat/g,"hemat")
    .replace(/\b(tumor|glioma|cancer|lymphoma|sarcoma)s\b/g,"$1")
    .replace(/[^a-z0-9]+/g," ").trim();
  const cache=new WeakMap();
  function index(t) {
    if(cache.has(t))return cache.get(t);
    const id=t.k||t.u.split("?t=")[1];
    const brain=/\/types\/brain(?:$|\/)|brain tumors section/i.test((t.info&&t.info.url)||t.d||"");
    let phrase=clean(t.n+" "+(aliases[id]||""));
    if(brain)phrase+=" brain tumor brain cancer cns neurooncology";
    if(t.a.includes("pediatric"))phrase+=" pediatric childhood";
    if(t.a.includes("adult"))phrase+=" adult";
    const entry={words:phrase.split(" "),phrase};
    cache.set(t,entry);
    return entry;
  }
  function matches(t,input) {
    if(!String(input||"").trim())return true;
    const q=clean(input).replace(/\b(?:children|child|kids|paediatric)\b/g,"pediatric");
    if(!q)return false;
    const {words,phrase}=index(t);
    if((/\bhodgkin\b/.test(q)&&!q.includes("non hodgkin")&&phrase.includes("non hodgkin"))||
       (/\bsmall cell\b/.test(q)&&!q.includes("non small")&&phrase.includes("non small")))return false;
    return q.split(" ").every(token=>words.some(w=>w===token||(token.length>=4&&w.startsWith(token))));
  }
  globalThis.enclaveTypeMatches=matches;
})();
