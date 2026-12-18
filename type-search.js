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
    "childhood-wilms-tumor":"nephroblastoma kidney renal cancer",
    "childhood-dysembryoplastic-neuroepithelial-tumor":"dnet",
    "childhood-non-hodgkin-lymphoma-nhl":"nhl",
    "rare-childhood-non-hodgkin-lymphomas":"nhl",
    "non-hodgkin-lymphoma":"nhl",
    "childhood-hodgkin-lymphoma":"hl",
    "hodgkin-lymphoma":"hl",
    "small-cell-lung-cancer":"sclc",
    "non-small-cell-lung-cancer":"nsclc",
    "colon-cancer":"colorectal bowel large intestine",
    "rectal-cancer":"colorectal bowel rectum",
    "kidney-cancer":"renal cancer",
    "childhood-hepatocellular-carcinoma":"hcc liver cancer",
    "mouth-oral-cavity-cancer":"oral cancer head and neck",
    "salivary-gland-cancer":"head and neck",
    "childhood-nasopharyngeal-carcinoma":"head and neck nasopharynx cancer",
    "throat-laryngeal-cancer":"larynx voice box head and neck",
    "endometrial-cancer":"uterus uterine womb endometrium",
    "pancreatic-cancer":"pancreas",
    "childhood-pancreatic-tumors":"pancreas",
    "esophageal-cancer":"esophagus oesophagus oesophageal",
    "biliary-cancer":"bile duct biliary tract cholangiocarcinoma gallbladder",
    "intrahepatic-cholangiocarcinoma-icc":"bile duct biliary liver cancer",
    "hepatocellular-carcinoma-hcc":"liver cancer",
    "childhood-hepatoblastoma":"liver cancer",
    "ovarian-cancer":"ovary ovaries",
    "childhood-ovarian-tumors":"ovary ovaries",
    "cervical-cancer":"cervix",
    "testicular-cancer":"testicle testis testes",
    "childhood-testicular-tumors":"testicle testis testes",
    "childhood-retinoblastoma":"eye retinal retina cancer",
    "childhood-optic-nerve-glioma":"eye optic pathway",
    "childhood-melanoma":"skin cancer",
    "melanoma":"skin cancer",
    "merkel-cell-carcinoma":"skin cancer",
    "skin-cancer":"basal cell carcinoma cutaneous squamous",
    "myelodysplastic-syndromes-mds":"blood cancer",
    "childhood-myelodysplastic-syndrome-mds":"blood cancer",
    "myeloproliferative-neoplasms-mpns":"blood cancer",
    "waldenstrom-s-macroglobulinemia":"blood cancer",
    "ewing-sarcoma":"bone",
    "childhood-ewing-sarcoma":"bone",
    "childhood-osteosarcoma":"bone cancer",
    "stomach-gastric-cancer":"stomach cancer"
  };
  const clean = s => String(s||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase()
    .replace(/['’]s\b/g,"").replace(/\bat[\s/.-]*rt\b/g,"atrt")
    .replace(/\bnon[- ]?(small|hodgkin)/g,"non $1")
    .replace(/\b(hodgkin|ewing)s\b/g,"$1").replace(/\bbreat\b/g,"breast")
    .replace(/\bhead\s*(?:&|and|[-/])\s*neck\b/g,"head and neck")
    .replace(/\bneuro[ -]?oncology\b/g,"neurooncology")
    .replace(/tumour/g,"tumor").replace(/leukaemia/g,"leukemia").replace(/haemat/g,"hemat")
    .replace(/\b(tumor|glioma|cancer|lymphoma|sarcoma)s\b/g,"$1")
    .replace(/[^a-z0-9]+/g," ").trim();
  // Recognize old query links, pre-rendered diagnosis pages and raw keys.
  const slug=t=>t.k||String(t.u||"").replace(/^.*[?&]t=|^.*?diagnosis-/,"").split(/[?#]/)[0].replace(/\.html$/,"");
  const cache=new WeakMap();
  function index(t) {
    if(cache.has(t))return cache.get(t);
    const id=slug(t);
    const brain=/\/types\/brain(?:$|\/)|brain tumors section/i.test((t.info&&t.info.url)||t.d||"");
    let phrase=clean(t.n+" "+(aliases[id]||""));
    if(/\b(leukemia|lymphoma|myeloma)\b/.test(phrase))phrase+=" blood cancer";
    if(brain)phrase+=" brain tumor brain cancer cns neurooncology";
    if(t.a.includes("pediatric"))phrase+=" pediatric childhood";
    if(t.a.includes("adult"))phrase+=" adult";
    const entry={words:phrase.split(" "),phrase};
    cache.set(t,entry);
    return entry;
  }
  // Parse navigational queries separately. Never forward free text or location.
  function trialHref(input,rows) {
    if(!/\btrials?\b/.test(clean(input)))return "";
    const id=rows.length===1?slug(rows[0]):"";
    return "finder.html"+(/^[a-z0-9-]+$/.test(id)?"?t="+id:"");
  }
  function matches(t,input) {
    if(!String(input||"").trim())return true;
    let q=clean(input).replace(/\b(?:children|child|kids|paediatric)\b/g,"pediatric");
    if(/\btrials?\b/.test(q)){
      q=q.replace(/\b(?:clinical|trials?|finder|find|search|for|a|near|me|open|recruiting)\b/g," ").replace(/\s+/g," ").trim();
      if(/^(?:adult |pediatric )?cancer$/.test(q))return false;
    }
    if(!q)return false;
    const {words,phrase}=index(t);
    if((/\bhodgkin\b/.test(q)&&!q.includes("non hodgkin")&&phrase.includes("non hodgkin"))||
       (/\bsmall cell\b/.test(q)&&!q.includes("non small")&&phrase.includes("non small")))return false;
    return q.split(" ").every(token=>words.some(w=>w===token||(token.length>=4&&w.startsWith(token))));
  }
  globalThis.enclaveTypeMatches=matches;
  globalThis.enclaveTrialHref=trialHref;
})();
