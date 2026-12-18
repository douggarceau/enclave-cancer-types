"""Daily feed update for Enclave cancer types.

For each cancer type in data/types.json this collects:
  - research papers added to PubMed in the last 30 days (NCBI E-utilities)
  - clinical trials updated most recently (ClinicalTrials.gov API v2)
and merges them into feeds/<slug>.json, newest first, keeping the latest 60 items.
Every item is a real record with its own title, date and source link.
Uses only the Python standard library.
"""
import json, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TYPES = json.load(open(os.path.join(ROOT, "data", "types.json"), encoding="utf-8"))
FEEDS = os.path.join(ROOT, "feeds")
os.makedirs(FEEDS, exist_ok=True)
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
NCBI = {"tool": "enclave-cancer-types", "email": "publisher@islandnewsmedia.com"}
KEEP = 80
PED = '(child*[tiab] OR pediatric[tiab] OR paediatric[tiab] OR adolescen*[tiab] OR infant*[tiab])'
STATUS = {"RECRUITING": "Recruiting", "NOT_YET_RECRUITING": "Not yet recruiting", "ACTIVE_NOT_RECRUITING": "Active, not recruiting",
          "COMPLETED": "Completed", "TERMINATED": "Terminated", "WITHDRAWN": "Withdrawn", "SUSPENDED": "Suspended",
          "ENROLLING_BY_INVITATION": "Enrolling by invitation", "UNKNOWN": "Status unknown"}
_last = [0.0]


def get(url, params, pubmed=False):
    if pubmed:  # NCBI allows 3 requests per second without an API key
        wait = 0.4 - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
    full = url + "?" + urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            req = urllib.request.Request(full, headers={"User-Agent": "enclave-cancer-types/1.0 (publisher@islandnewsmedia.com)"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def papers(t):
    term = "(" + " OR ".join(f'"{p}"[tiab]' for p in t["q"]) + ")"
    if t.get("ped"):
        term += " AND " + PED
    s = get(EUTILS + "esearch.fcgi", {"db": "pubmed", "term": term, "datetype": "edat", "reldate": 30,
                                      "sort": "pub_date", "retmax": 15, "retmode": "json", **NCBI}, pubmed=True)
    ids = s.get("esearchresult", {}).get("idlist", [])
    if not ids:
        return []
    r = get(EUTILS + "esummary.fcgi", {"db": "pubmed", "id": ",".join(ids), "retmode": "json", **NCBI}, pubmed=True).get("result", {})
    out = []
    for i in ids:
        d = r.get(i)
        if not d or not d.get("title"):
            continue
        added = next((h["date"][:10].replace("/", "-") for h in d.get("history", []) if h.get("pubstatus") == "entrez"), None)
        if not added:
            continue
        journal = d.get("fulljournalname") or d.get("source") or ""
        au = [a.get("name", "") for a in d.get("authors", []) if a.get("authtype", "Author") == "Author" and a.get("name")]
        doi = next((x.get("value") for x in d.get("articleids", []) if x.get("idtype") == "doi"), "")
        cite = {"au": au[:6], "more": len(au) > 6, "j": d.get("source") or journal, "y": d.get("pubdate", ""), "v": d.get("volume", ""),
                "i": d.get("issue", ""), "p": d.get("pages", ""), "doi": doi, "pmid": i}
        out.append({"id": "pmid:" + i, "kind": "paper", "title": d["title"].strip(), "url": f"https://pubmed.ncbi.nlm.nih.gov/{i}/",
                    "date": added, "meta": (journal[:1].upper() + journal[1:]) + (" · " + d["pubdate"] if d.get("pubdate") else ""), "c": cite, "x": _pinfo(d)})
    return out


OPEN = {"RECRUITING", "ENROLLING_BY_INVITATION"}


def _trial_query(t, extra, size, with_loc):
    fields = "NCTId,BriefTitle,OverallStatus,LastUpdatePostDate,StudyFirstPostDate" + (",LocationCountry,LocationState" if with_loc else "")
    params = {"query.cond": " OR ".join(f'"{p}"' for p in t["q"]), "sort": "LastUpdatePostDate:desc", "pageSize": size, "fields": fields, **extra}
    if t.get("ped"):
        params["aggFilters"] = "ages:child"
    return get("https://clinicaltrials.gov/api/v2/studies", params).get("studies", [])


def trials(t):
    studies = []
    for extra, size in (({}, 10), ({"filter.overallStatus": "RECRUITING|ENROLLING_BY_INVITATION"}, 20)):
        try:
            studies += _trial_query(t, extra, size, True)
        except urllib.error.HTTPError as e:
            if e.code != 400:
                raise
            studies += _trial_query(t, extra, size, False)
    out, seen = [], set()
    for s in studies:
        p = s.get("protocolSection", {})
        nct = p.get("identificationModule", {}).get("nctId")
        title = p.get("identificationModule", {}).get("briefTitle")
        sm = p.get("statusModule", {})
        upd = sm.get("lastUpdatePostDateStruct", {}).get("date")
        first = sm.get("studyFirstPostDateStruct", {}).get("date")
        if not (nct and title and upd) or nct in seen:
            continue
        seen.add(nct)
        st = sm.get("overallStatus", "")
        locs = []
        for l in p.get("contactsLocationsModule", {}).get("locations", []) or []:
            k = (l.get("country") or "") + "|" + (l.get("state") or "")
            if l.get("country") and k not in locs:
                locs.append(k)
        label = "New trial" if first == upd else "Trial update"
        out.append({"id": "nct:" + nct, "kind": "trial", "title": title.strip(), "url": f"https://clinicaltrials.gov/study/{nct}",
                    "date": upd, "label": label, "st": st, "loc": locs[:150],
                    "meta": nct + " · " + STATUS.get(st, st.replace("_", " ").title())})
    return out


GLOSS = "https://webapis.cancer.gov/glossary/v1/Terms/Cancer.gov/Patient/en/"
STOP = set("""treatment treatments therapy therapies patient patients children child clinical research cancer cancers disease diseases
study studies trial trials adult adults infant infants pediatric paediatric childhood adolescent adolescents survival women people family
response risk stage normal tissue tissues analysis outcome outcomes results review systematic cohort retrospective prospective single center
associated between following including compared versus effects effect management evaluation patterns quality report reports case cases
program programs during before against without within after among across""".split())


def lookup(term):
    pretty = term.lower().replace(" ", "-")
    url = GLOSS + urllib.parse.quote(pretty)
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "enclave-cancer-types/1.0 (publisher@islandnewsmedia.com)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.loads(r.read().decode("utf-8"))
                txt = (d.get("definition") or {}).get("text") or ""
                if not txt:
                    return False
                return {"t": d.get("termName") or term, "d": txt.strip(), "p": ((d.get("pronunciation") or {}).get("key") or ""),
                        "u": "https://www.cancer.gov/publications/dictionaries/cancer-terms/def/" + (d.get("prettyUrlName") or pretty)}
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return False
            time.sleep(2 * (attempt + 1))
        except Exception:
            time.sleep(2 * (attempt + 1))
    return None  # unknown: try again next run


def build_glossary(limit=1500, budget=720):
    """Plain-language definitions from the NCI Dictionary of Cancer Terms for medical words used on the site."""
    import re
    hp, mp = os.path.join(FEEDS, "_glossary_all.json"), os.path.join(FEEDS, "_glossary_miss.json")
    hits = json.load(open(hp, encoding="utf-8")) if os.path.exists(hp) else {}
    miss = set(json.load(open(mp, encoding="utf-8"))) if os.path.exists(mp) else set()
    words = set()
    texts = [t["n"] for t in TYPES]
    for f in os.listdir(FEEDS):
        if f.endswith(".json") and not f.startswith("_"):
            texts += [i["title"] for i in json.load(open(os.path.join(FEEDS, f), encoding="utf-8")).get("items", [])]
    for t in TYPES:  # multi-word names of the cancer types, e.g. "acute myeloid leukemia"
        base = re.sub(r"^(Rare |Relapsed )?Childhood ", "", t["n"])
        base = re.sub(r"\s*\([^)]*\)", "", base).strip().lower()
        if " " in base:
            words.add(base)
        ws = re.findall(r"[a-z][a-z-]+", base)
        for a, b in zip(ws, ws[1:]):
            words.add(a + " " + b)
    for tx in texts:
        for w in re.findall(r"[A-Za-z][a-z]{6,}", tx):
            w = w.lower()
            if w not in STOP:
                words.add(w)
    todo = [w for w in sorted(words) if w not in hits and w not in miss][:limit]
    t0 = time.time()
    for w in todo:
        if time.time() - t0 > budget:
            break  # the rest are looked up on the next daily run
        r = lookup(w)
        if not r and w.endswith("s") and not w.endswith(("ss", "is", "us")):
            r2 = lookup(w[:-1])
            if r2:
                r = r2
        if r:
            hits[w] = r
        elif r is False:
            miss.add(w)
        time.sleep(0.12)
    json.dump(hits, open(hp, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    json.dump(sorted(miss), open(mp, "w", encoding="utf-8"), indent=0)
    # small list of terms for the pages, plus definitions split by first letter
    json.dump(sorted(hits, key=len, reverse=True), open(os.path.join(FEEDS, "_glossary_terms.json"), "w"), indent=0)
    shards = {}
    for w, r in hits.items():
        shards.setdefault(w[0], {})[w] = r
    os.makedirs(os.path.join(FEEDS, "glossary"), exist_ok=True)
    for k, v in shards.items():
        json.dump(v, open(os.path.join(FEEDS, "glossary", k + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return len(hits), len(todo)


def build_pediatric():
    """Combine the feeds of the pediatric-only cancer types into feeds/_pediatric.json, newest first."""
    merged = {}
    for t in TYPES:
        if "pediatric" not in t["a"] or "adult" in t["a"]:
            continue
        path = os.path.join(FEEDS, t["k"] + ".json")
        if not os.path.exists(path):
            continue
        for i in json.load(open(path, encoding="utf-8")).get("items", []):
            m = merged.setdefault(i["id"], dict(i, types=[]))
            if i["date"] > m["date"]:
                m.update({k: v for k, v in i.items() if k != "types"})
            if t["k"] not in [x["k"] for x in m["types"]]:
                m["types"].append({"k": t["k"], "n": t["n"]})
    items = sorted(merged.values(), key=lambda i: (i["date"], i["id"]), reverse=True)[:400]
    json.dump({"updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "items": items},
              open(os.path.join(FEEDS, "_pediatric.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return len(items)



SITE = "https://enclavecancer.com/"
UA = {"User-Agent": "enclave-cancer-types/1.0 (publisher@islandnewsmedia.com)"}


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def _age_days(stamp):
    try:
        return (datetime.now(timezone.utc) - datetime.strptime(stamp[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)).days
    except Exception:
        return 9999


def _fetch(url, data=None, timeout=40, method=None):
    req = urllib.request.Request(url, data=data, headers=dict(UA, **({"Content-Type": "application/json"} if data else {})), method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _strip(html):
    import re, html as H
    t = re.sub(r"<\s*(br|/p|/li|/h\d)\s*/?>", "\n", html or "", flags=re.I)
    t = re.sub(r"<li[^>]*>", "\n• ", t, flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    t = H.unescape(t).replace("\xa0", " ")
    return [re.sub(r"[ \t]+", " ", x).strip() for x in t.split("\n") if x.strip()]


# ---------- feeds for news readers (RSS) ----------
def _rss(title, link, desc, items):
    from xml.sax.saxutils import escape as e
    from email.utils import format_datetime
    def rfc(d):
        try:
            return format_datetime(datetime.strptime(d[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc))
        except Exception:
            return ""
    body = "".join(f"<item><title>{e(i['title'])}</title><link>{e(i['url'])}</link><guid isPermaLink=\"false\">{e(i['id'])}</guid>"
                   f"<pubDate>{rfc(i.get('date', ''))}</pubDate><description>{e(i.get('meta', ''))}</description></item>" for i in items)
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>{e(title)}</title><link>{e(link)}</link>'
            f"<description>{e(desc)}</description><language>en-us</language><lastBuildDate>{format_datetime(datetime.now(timezone.utc))}</lastBuildDate>{body}</channel></rss>\n")


def build_rss():
    d = os.path.join(FEEDS, "rss")
    os.makedirs(d, exist_ok=True)
    n = 0
    for t in TYPES:
        path = os.path.join(FEEDS, t["k"] + ".json")
        if not os.path.exists(path):
            continue
        items = json.load(open(path, encoding="utf-8")).get("items", [])[:30]
        open(os.path.join(d, t["k"] + ".xml"), "w", encoding="utf-8").write(
            _rss("Enclave: " + t["n"], SITE + "type.html?t=" + t["k"], "New research papers and clinical trial updates for " + t["n"] + ", checked daily.", items))
        n += 1
    pp = os.path.join(FEEDS, "_pediatric.json")
    if os.path.exists(pp):
        open(os.path.join(d, "_pediatric.xml"), "w", encoding="utf-8").write(
            _rss("Enclave: Pediatric Oncology News", SITE + "news.html", "New pediatric cancer research papers and clinical trial updates, checked daily.",
                 json.load(open(pp, encoding="utf-8")).get("items", [])[:50]))
    gp = os.path.join(FEEDS, "_grants.json")
    if os.path.exists(gp):
        g = json.load(open(gp, encoding="utf-8")).get("items", [])
        g = sorted(g, key=lambda x: x.get("posted", ""), reverse=True)[:50]
        open(os.path.join(d, "_grants.xml"), "w", encoding="utf-8").write(
            _rss("Enclave: Research Grants", SITE + "grants.html", "Open and forecast cancer research funding opportunities from Grants.gov.",
                 [{"id": "grant:" + x["id"], "title": x["title"], "url": x["url"], "date": x.get("posted", ""),
                   "meta": x.get("agency", "") + (" · Closes " + x["close"] if x.get("close") else "")} for x in g]))
    fp = os.path.join(FEEDS, "_fda.json")
    if os.path.exists(fp):
        open(os.path.join(d, "_fda.xml"), "w", encoding="utf-8").write(
            _rss("Enclave: FDA Cancer Drug Approvals", SITE + "fda.html", "FDA oncology and hematologic malignancy approval notifications.",
                 json.load(open(fp, encoding="utf-8")).get("items", [])[:50]))
    return n


# ---------- research grants (Grants.gov) ----------
GG = "https://api.grants.gov/v1/api/"
GRANT_WORDS = ["cancer", "oncology", "tumor", "leukemia", "lymphoma", "neoplasm", "carcinoma", "sarcoma", "glioma", "neuroblastoma", "myeloma", "pediatric cancer"]
NCI_ALN = {"93.393", "93.394", "93.395", "93.396", "93.397", "93.398", "93.399", "93.353"}
CANCER_RE = None


def _cancer_re():
    import re
    global CANCER_RE
    if CANCER_RE is None:
        CANCER_RE = re.compile(r"\b(cancers?|oncolog\w*|tumou?rs?|leuk[a]?emias?|lymphomas?|neoplas\w*|carcinomas?|sarcomas?|gliomas?|glioblastoma|"
                               r"\w*blastomas?|myelomas?|metasta\w*|malignan\w*)\b", re.I)
    return CANCER_RE


def _gg(endpoint, body):
    for attempt in range(3):
        try:
            d = json.loads(_fetch(GG + endpoint, json.dumps(body).encode(), timeout=60).decode("utf-8"))
            return d.get("data") or {}
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def _mdy(s):
    try:
        return datetime.strptime(s.strip()[:10], "%m/%d/%Y").strftime("%Y-%m-%d")
    except Exception:
        return ""


def build_grants(budget=900):
    import re
    t0 = time.time()
    hits = {}
    for kw in GRANT_WORDS:
        start = 0
        while start < 500:
            d = _gg("search2", {"keyword": kw, "oppStatuses": "forecasted|posted", "rows": 100, "startRecordNum": start})
            hs = d.get("oppHits") or []
            for h in hs:
                if h.get("id"):
                    hits[str(h["id"])] = h
            start += len(hs)
            if not hs or start >= int(d.get("hitCount") or 0):
                break
            time.sleep(0.4)
        time.sleep(0.4)
    cp = os.path.join(FEEDS, "_grants_cache.json")
    cache = json.load(open(cp, encoding="utf-8")) if os.path.exists(cp) else {}
    rx = _cancer_re()
    out = []
    fetched = 0
    for gid, h in hits.items():
        alns = {v for k, v in h.items() if isinstance(v, list) for v in v if isinstance(v, str) and re.fullmatch(r"\d\d\.\d{3}", v)}
        strong = bool(rx.search(h.get("title", ""))) or bool(alns & NCI_ALN)
        c = cache.get(gid)
        if (not c or _age_days(c.get("fetched", "")) > 7) and time.time() - t0 < budget:
            try:
                d = _gg("fetchOpportunity", {"opportunityId": int(gid)})
                syn = d.get("synopsis") or d.get("forecast") or {}
                desc = " ".join(_strip(syn.get("synopsisDesc") or syn.get("forecastDesc") or ""))
                c = {"fetched": _now()[:10], "desc": desc[:4000],
                     "cname": (syn.get("agencyContactName") or "").strip(), "cemail": (syn.get("agencyContactEmail") or "").strip(),
                     "cphone": (syn.get("agencyContactPhone") or "").strip(), "ceiling": str(syn.get("awardCeiling") or "").strip(),
                     "total": str(syn.get("estimatedFunding") or "").strip(), "elig": " ".join(_strip(syn.get("applicantEligibilityDesc") or ""))[:600],
                     "progs": [x.get("programTitle", "") for x in (d.get("cfdas") or []) if x.get("programTitle")],
                     "datedesc": " ".join(_strip(syn.get("responseDateDesc") or ""))[:400]}
                cache[gid] = c
                fetched += 1
                time.sleep(0.3)
            except Exception as e:
                print("grant detail failed", gid, e, file=sys.stderr)
        c = c or {}
        if not strong and len(rx.findall(c.get("desc", ""))) < 3:
            continue  # not a cancer research opportunity
        email = c.get("cemail", "")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", email or ""):
            email = ""
        out.append({"id": gid, "num": h.get("number", ""), "title": (h.get("title") or "").strip(), "agency": h.get("agency") or h.get("agencyName") or "",
                    "agencyCode": h.get("agencyCode", ""), "status": h.get("oppStatus", ""), "posted": _mdy(h.get("openDate", "")),
                    "close": _mdy(h.get("closeDate", "")), "url": "https://www.grants.gov/search-results-detail/" + gid,
                    "contact": {"name": c.get("cname", "")[:120], "email": email, "phone": c.get("cphone", "")[:40]},
                    "ceiling": c.get("ceiling", ""), "total": c.get("total", ""), "desc": c.get("desc", "")[:700],
                    "progs": c.get("progs", [])[:4], "datedesc": c.get("datedesc", "")})
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = [g for g in out if not g["close"] or g["close"] >= today]
    out.sort(key=lambda g: (g["close"] == "", g["close"] or "9999", g["title"]))
    keep = {g["id"] for g in out}
    cache = {k: v for k, v in cache.items() if k in keep or _age_days(v.get("fetched", "")) < 30}
    json.dump(cache, open(cp, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    json.dump({"updated": _now(), "items": out}, open(os.path.join(FEEDS, "_grants.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return len(out), fetched


# ---------- plain-language summaries for patients (MedlinePlus) ----------
PATIENT_VER = 3
BROADER = [(r"astrocytoma|glioma|glioblastoma|ependymoma|medulloblastoma|craniopharyngioma|choroid plexus|ganglioglioma|germinoma|oligodendroglioma|xanthoastrocytoma|neuroectodermal|pineoblastoma|teratoid|dysembryoplastic|gliomatosis", "childhood brain tumors", "brain"),
           (r"sarcoma|adamantinoma|desmoid|fibrous histiocytoma|nerve sheath|neurofibrosarcoma", "soft tissue sarcoma", "sarcoma"),
           (r"lymphoma", "non-hodgkin lymphoma", "lymphoma"), (r"hepatoblastoma", "liver cancer", "liver"),
           (r"bone marrow failure|dyskeratosis|shwachman", "bone marrow diseases", "marrow"),
           (r"biliary", "bile duct cancer", "bile"), (r"thrombocytopenia", "platelet disorders", "platelet"),
           (r"polycythemia", "polycythemia vera", "polycythemia"), (r"histiocytosis|lymphohistiocytosis", "histiocytosis", "histiocytosis"),
           (r"mastocytosis", "mastocytosis", "mastocytosis"), (r"thym", "thymus cancer", "thym"), (r"egfr|lung", "lung cancer", "lung"),
           (r"nasopharyngeal", "head and neck cancer", "head and neck"), (r"neuroendocrine|carcinoid", "neuroendocrine tumors", "neuroendocrine|carcinoid"),
           (r"carney triad", "gastrointestinal stromal tumors", "stromal")]


def _mlp_search(term, ok):
    import xml.etree.ElementTree as ET
    x = _fetch("https://wsearch.nlm.nih.gov/ws/query?" + urllib.parse.urlencode({"db": "healthTopics", "term": term, "retmax": 5}), timeout=30)
    for doc in ET.fromstring(x).iter("document"):
        f = {c.get("name"): (c.text or "") for c in doc.findall("content")}
        title = " ".join(_strip(f.get("title", "")))
        summ = _strip(f.get("FullSummary", ""))
        if summ and ok(title, summ, f):
            return {"title": title, "url": doc.get("url", ""), "summary": summ[:40]}
    return None


def _slug(x):
    import re
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", x.lower())).strip("-")


def _page_ok(url, must):
    """True when the page loads and was not redirected away from the expected address."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; EnclaveCancerResources/1.0; +https://enclavecancer.com)"})
        with urllib.request.urlopen(req, timeout=15) as r:
            r.read(2048)
            return r.status == 200 and must in r.geturl()
    except Exception:
        return False


def _pdq_points(url):
    """Key points from an NCI PDQ patient summary, grouped by section."""
    import re, html as H
    page = _fetch(url, timeout=40).decode("utf-8", "replace")
    heads = [(m.start(), re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", m.group(1)))).strip()) for m in re.finditer(r"<h2[^>]*>(.*?)</h2>", page, re.S | re.I)]
    secs = []
    for m in re.finditer(r">\s*Key Points\s*<", page):
        chunk = page[m.end():m.end() + 12000]
        u = re.search(r"<ul[^>]*>(.*?)</ul>", chunk, re.S | re.I)
        if not u:
            continue
        pts = [re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", li))).strip() for li in re.findall(r"<li[^>]*>(.*?)</li>", u.group(1), re.S | re.I)]
        pts = [x for x in pts if 8 < len(x) < 400]
        h = next((t for pos, t in reversed(heads) if pos < m.start()), "")
        if pts:
            if secs and secs[-1]["h"] == h:
                secs[-1]["pts"] += [x for x in pts if x not in secs[-1]["pts"]]
            else:
                secs.append({"h": h, "pts": pts})
    return secs[:8]


def _genetics(t):
    """Plain-language description from MedlinePlus Genetics, for inherited conditions and blood disorders."""
    import re
    base = re.sub(r"\s*\([^)]*\)", "", t["n"]).lower().replace("childhood ", "").replace("relapsed ", "").replace("rare ", "").strip()
    cands = [_slug(base)]
    extra = {"thalassemia": "beta-thalassemia", "systemic mastocytosis": "mastocytosis", "sickle cell disease": "sickle-cell-disease"}
    if base in extra:
        cands.insert(0, extra[base])
    for c in cands:
        try:
            d = json.loads(_fetch("https://medlineplus.gov/download/genetics/condition/" + c + ".json", timeout=20).decode("utf-8"))
        except Exception:
            continue
        found = []

        def walk(o):
            if isinstance(o, dict):
                if o.get("text-role") == "description" and o.get("html"):
                    found.append(o["html"])
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(d)
        if found:
            return {"title": d.get("name") or base.title(), "url": d.get("ghr-page") or "https://medlineplus.gov/genetics/condition/" + c + "/",
                    "paras": _strip(found[0])[:12]}
    return None


def _more_links(t):
    import re
    from concurrent.futures import ThreadPoolExecutor
    base = re.sub(r"\s*\([^)]*\)", "", t["n"]).lower()
    base = re.sub(r"^(rare |relapsed )", "", base).strip()
    child = base.startswith("childhood ")
    core = _slug(base.replace("childhood ", ""))
    acs = [core] + ([core + "-in-children", "childhood-" + core] if child else [])
    cnet = [core] + ([core + "-childhood", "childhood-" + core] if child else [])
    jobs = [("American Cancer Society", "https://www.cancer.org/cancer/types/" + c + ".html", "/types/" + c) for c in acs] + \
           [("Cancer.Net (American Society of Clinical Oncology)", "https://www.cancer.net/cancer-types/" + c, "/cancer-types/" + c) for c in cnet]
    with ThreadPoolExecutor(6) as ex:
        ok = list(ex.map(lambda j: _page_ok(j[1], j[2]), jobs))
    out, seen = [], set()
    for (src, url, _), good in zip(jobs, ok):
        if good and src not in seen:
            seen.add(src)
            out.append({"src": src, "u": url})
    return out


def build_patient(budget=1500):
    import re
    import xml.etree.ElementTree as ET
    d = os.path.join(FEEDS, "patient")
    os.makedirs(d, exist_ok=True)
    t0 = time.time()
    done = 0
    pp = os.path.join(FEEDS, "_pdq.json")
    pdq_all = (json.load(open(pp, encoding="utf-8")).get("types") or {}) if os.path.exists(pp) else {}
    pdq_cache = {}
    for t in TYPES:
        path = os.path.join(d, t["k"] + ".json")
        if os.path.exists(path):
            old = json.load(open(path, encoding="utf-8"))
            if _age_days(old.get("fetched", "")) < 30 and PATIENT_VER <= old.get("v", 0):
                continue
        if time.time() - t0 > budget:
            break
        q = re.sub(r"\s*\([^)]*\)", "", t["n"]).replace("Rare ", "").replace("Relapsed ", "").strip()
        try:
            qw = {w for w in re.findall(r"[a-z]+", q.lower()) if len(w) > 3 and w not in ("childhood", "cancer", "tumors", "tumor", "adult")}
            res = _mlp_search(q, lambda title, summ, f: not qw or any(w in (title + " " + " ".join(summ) + " " + " ".join(_strip(f.get("altTitle", "")))).lower() for w in qw))
            if not res:
                for pat, term, must in BROADER:
                    if re.search(pat, t["n"].lower()):
                        time.sleep(0.8)
                        res = _mlp_search(term, lambda title, summ, f, must=must: re.search(must, title.lower()) is not None)
                        if res:
                            res["broader"] = True
                        break
            rec = {"fetched": _now(), "v": PATIENT_VER, "type": t["n"], "mlp": res}
            P = (pdq_all.get(t["k"]) or [])
            if P:
                try:
                    if P[0]["patient"] not in pdq_cache:
                        pdq_cache[P[0]["patient"]] = _pdq_points(P[0]["patient"])
                        time.sleep(0.3)
                    if pdq_cache[P[0]["patient"]]:
                        rec["pdq"] = {"t": P[0]["t"], "url": P[0]["patient"], "secs": pdq_cache[P[0]["patient"]]}
                except Exception as e:
                    print("pdq key points failed", t["n"], e, file=sys.stderr)
            g = _genetics(t)
            if g:
                rec["gen"] = g
            rec["links"] = _more_links(t)
            json.dump(rec, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
            done += 1
        except Exception as e:
            print("patient summary failed", t["n"], e, file=sys.stderr)
        time.sleep(0.8)  # MedlinePlus allows 85 requests a minute
    return done


# ---------- NCI PDQ summaries (patient and health professional versions) ----------
def build_pdq(budget=600):
    import re, html as H
    pp = os.path.join(FEEDS, "_pdq.json")
    old = json.load(open(pp, encoding="utf-8")) if os.path.exists(pp) else {}
    if old.get("fetched") and _age_days(old["fetched"]) < 30 and old.get("types"):
        return len(old["types"])
    t0 = time.time()
    pages, checked = {}, {}
    out = {}
    for t in TYPES:
        u = t["info"]["url"]
        if "cancer.gov/types" not in u or time.time() - t0 > budget:
            continue
        if u not in pages:
            try:
                html = _fetch(u, timeout=40).decode("utf-8", "replace")
                links = {}
                for href, txt in re.findall(r'<a[^>]+href="((?:https://www\.cancer\.gov)?/types/[^"#?]+/patient/[^"#?]+-pdq)"[^>]*>(.*?)</a>', html, re.S):
                    href = href if href.startswith("http") else "https://www.cancer.gov" + href
                    txt = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", txt))).strip()
                    if txt and href not in links:
                        links[href] = txt
                pages[u] = links
            except Exception as e:
                print("pdq page failed", u, e, file=sys.stderr)
                pages[u] = {}
            time.sleep(0.5)
        base = re.sub(r"\s*\([^)]*\)", "", t["n"]).lower()
        words = {w for w in re.findall(r"[a-z]+", base) if len(w) > 2 and w not in ("childhood", "rare", "relapsed", "and", "the", "cancer", "tumors", "tumor")}
        child = t["n"].startswith(("Childhood", "Rare Childhood", "Relapsed Childhood"))
        scored = []
        for href, txt in pages[u].items():
            lw = set(re.findall(r"[a-z]+", txt.lower()))
            sc = len(words & lw) + (1 if child == ("child" in href) else -2)
            if words & lw:
                scored.append((sc, href, txt))
        scored.sort(reverse=True)
        res = []
        for sc, href, txt in scored[:2]:
            hp = href.replace("/patient/", "/hp/")
            if hp not in checked:
                try:
                    _fetch(hp, timeout=30, method="HEAD")
                    checked[hp] = True
                except Exception:
                    checked[hp] = False
                time.sleep(0.3)
            res.append({"t": txt, "patient": href, "hp": hp if checked[hp] else ""})
        if res:
            out[t["k"]] = res
    json.dump({"fetched": _now(), "types": out}, open(pp, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return len(out)


# ---------- licensed clinicians listed at their own request, checked against the NPI registry ----------
def build_clinicians():
    import re
    src = os.path.join(ROOT, "data", "clinicians.json")
    req = json.load(open(src, encoding="utf-8")) if os.path.exists(src) else []
    out = []
    for c in req:
        npi = re.sub(r"\D", "", str(c.get("npi", "")))
        if len(npi) != 10:
            continue
        try:
            r = json.loads(_fetch("https://npiregistry.cms.hhs.gov/api/?" + urllib.parse.urlencode({"version": "2.1", "number": npi}), timeout=30).decode("utf-8"))
            res = (r.get("results") or [None])[0]
            if not res or res.get("enumeration_type") != "NPI-1":
                continue
            b = res.get("basic", {})
            if b.get("status", "A") != "A" or b.get("last_name", "").lower() != str(c.get("last", "")).strip().lower():
                continue
            tx = next((x for x in res.get("taxonomies", []) if x.get("primary")), (res.get("taxonomies") or [{}])[0])
            out.append({"name": " ".join(x for x in [b.get("first_name", "").title(), b.get("last_name", "").title()] if x) + (", " + b["credential"] if b.get("credential") else ""),
                        "npi": npi, "specialty": tx.get("desc", ""), "state": tx.get("state", ""), "institution": c.get("institution", ""),
                        "email": c.get("email", ""), "phone": c.get("phone", ""), "web": c.get("web", ""), "types": c.get("types", []), "checked": _now()[:10]})
        except Exception as e:
            print("NPI check failed", npi, e, file=sys.stderr)
        time.sleep(0.3)
    json.dump({"updated": _now(), "items": out}, open(os.path.join(FEEDS, "_clinicians.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return len(out)



# ---------- FDA cancer drug approvals ----------
FDA_URL = "https://www.fda.gov/drugs/resources-information-approved-drugs/oncology-cancer-hematologic-malignancies-approval-notifications"


def build_fda():
    import re, html as H
    page = ""
    for attempt in range(3):
        try:
            req = urllib.request.Request(FDA_URL, headers={"User-Agent": "Mozilla/5.0 (compatible; EnclaveCancerResources/1.0; +https://enclavecancer.com)",
                                                           "Accept": "text/html,application/xhtml+xml", "Accept-Language": "en-US,en;q=0.9"})
            with urllib.request.urlopen(req, timeout=60) as r:
                page = r.read().decode("utf-8", "replace")
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(10 * (attempt + 1))
    items = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S | re.I):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S | re.I)
        if len(cells) < 2:
            continue
        m = re.search(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', cells[0], re.S)
        if not m:
            continue
        url = m.group(1) if m.group(1).startswith("http") else "https://www.fda.gov" + m.group(1)
        title = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", m.group(2)))).strip()
        summ = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", cells[1] if len(cells) > 2 else ""))).strip()
        dm = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", re.sub(r"<[^>]+>", " ", cells[-1]))
        date = f"{dm.group(3)}-{int(dm.group(1)):02d}-{int(dm.group(2)):02d}" if dm else ""
        if title:
            items.append({"id": "fda:" + url.rstrip("/").split("/")[-1][:80], "kind": "fda", "title": title, "url": url, "date": date, "meta": summ[:600]})
    if not items:
        raise RuntimeError("no approvals found on the FDA page")
    seen, out = set(), []
    for i in items:
        if i["id"] not in seen:
            seen.add(i["id"])
            out.append(i)
    out.sort(key=lambda i: i["date"], reverse=True)
    json.dump({"updated": _now(), "source": FDA_URL, "items": out[:300]}, open(os.path.join(FEEDS, "_fda.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return len(out)


# ---------- NIH-funded projects (NIH RePORTER) ----------
def build_funded(budget=900):
    d = os.path.join(FEEDS, "funded")
    os.makedirs(d, exist_ok=True)
    t0 = time.time()
    fy = datetime.now(timezone.utc).year
    done = 0
    for t in TYPES:
        path = os.path.join(d, t["k"] + ".json")
        if os.path.exists(path):
            old = json.load(open(path, encoding="utf-8"))
            if _age_days(old.get("fetched", "")) < 7 and old.get("v", 0) >= 2:
                continue
        if time.time() - t0 > budget:
            break
        def q(field):
            body = {"criteria": {"advanced_text_search": {"operator": "and", "search_field": field, "search_text": t["q"][0]},
                                 "fiscal_years": [fy, fy - 1], "include_active_projects": True, "exclude_subprojects": True},
                    "include_fields": ["ApplId", "ProjectNum", "ProjectTitle", "Organization", "PrincipalInvestigators", "FiscalYear", "AwardAmount",
                                       "AgencyIcAdmin", "ProjectStartDate", "ProjectEndDate"],
                    "offset": 0, "limit": 25, "sort_field": "award_amount", "sort_order": "desc"}
            return json.loads(_fetch("https://api.reporter.nih.gov/v2/projects/search", json.dumps(body).encode(), timeout=60).decode("utf-8"))
        try:
            r = q("projecttitle")
            if len(r.get("results") or []) < 10:
                time.sleep(1.1)
                r2 = q("projecttitle,abstracttext")
                seen = {p.get("appl_id") for p in r.get("results") or []}
                r["results"] = (r.get("results") or []) + [p for p in (r2.get("results") or []) if p.get("appl_id") not in seen][:25 - len(seen)]
                r["meta"] = r2.get("meta") or r.get("meta")
            out = []
            for p in r.get("results", []) or []:
                org = p.get("organization") or {}
                ic = p.get("agency_ic_admin") or {}
                out.append({"id": str(p.get("appl_id", "")), "num": p.get("project_num", ""), "title": (p.get("project_title") or "").strip(),
                            "pis": [x.get("full_name", "").title() for x in (p.get("principal_investigators") or []) if x.get("full_name")][:4],
                            "org": (org.get("org_name") or "").title(), "city": (org.get("org_city") or "").title(), "state": org.get("org_state") or "",
                            "fy": p.get("fiscal_year"), "amount": p.get("award_amount"), "ic": ic.get("name") or ic.get("abbreviation") or "",
                            "start": (p.get("project_start_date") or "")[:10], "end": (p.get("project_end_date") or "")[:10],
                            "url": "https://reporter.nih.gov/project-details/" + str(p.get("appl_id", ""))})
            json.dump({"fetched": _now(), "v": 2, "type": t["n"], "total": (r.get("meta") or {}).get("total", len(out)), "items": out},
                      open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
            done += 1
        except Exception as e:
            print("funded projects failed", t["n"], e, file=sys.stderr)
        time.sleep(1.1)  # NIH asks for no more than one request a second
    return done


# ---------- NCI questions to ask your doctor ----------
QPAGES = [("About your diagnosis", "Questions to Ask Your Doctor about Your Diagnosis", "https://www.cancer.gov/about-cancer/diagnosis-staging/questions"),
          ("About your treatment", "Questions to Ask Your Doctor about Your Treatment", "https://www.cancer.gov/about-cancer/treatment/questions")]


def build_questions():
    import re, html as H
    seed = json.load(open(os.path.join(ROOT, "data", "questions.json"), encoding="utf-8"))
    groups = []
    for g, src, url in QPAGES:
        page = _fetch(url, timeout=40).decode("utf-8", "replace")
        body = page[page.find("<main"):] if "<main" in page else page
        qs = []
        for li in re.findall(r"<li[^>]*>(.*?)</li>", body, re.S | re.I):
            t = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", li))).strip()
            if t.endswith("?") and 8 < len(t) < 220 and t not in qs:
                qs.append(t)
        old = next((x for x in seed["groups"] if x["g"] == g), {"q": []})
        groups.append({"g": g, "src": src, "url": url, "q": qs if len(qs) >= len(old["q"]) else old["q"]})
        time.sleep(0.5)
    groups += [x for x in seed["groups"] if x["g"] not in {g for g, _, _ in QPAGES}]
    json.dump({"source": "National Cancer Institute", "updated": _now(), "groups": groups}, open(os.path.join(FEEDS, "_questions.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return sum(len(x["q"]) for x in groups)

# ---------- paper details: publication type, retractions, free full text ----------
PT_KEEP = {"Preprint", "Retracted Publication", "Retraction of Publication", "Review", "Systematic Review", "Meta-Analysis",
           "Randomized Controlled Trial", "Clinical Trial", "Clinical Trial, Phase I", "Clinical Trial, Phase II", "Clinical Trial, Phase III",
           "Clinical Trial, Phase IV", "Practice Guideline", "Guideline", "Editorial", "Comment", "Letter", "News", "Published Erratum",
           "Case Reports", "Expression of Concern"}


def _pinfo(d):
    import re
    x = {"pt": [p for p in d.get("pubtype", []) if p in PT_KEEP]}
    for a in d.get("articleids", []):
        if a.get("idtype") == "pmc" and a.get("value"):
            x["pmc"] = a["value"]
        if a.get("idtype") == "pmcid":
            m = re.search(r"embargo-date:\s*(\d{4})/(\d{2})/(\d{2})", a.get("value", ""))
            if m:
                x["emb"] = "-".join(m.groups())
    return x


def build_paperinfo(budget=900):
    """Refresh publication type, retraction and free-full-text details for every paper in the feeds."""
    from concurrent.futures import ThreadPoolExecutor
    t0 = time.time()
    feeds = {}
    for t in TYPES:
        path = os.path.join(FEEDS, t["k"] + ".json")
        if os.path.exists(path):
            feeds[path] = json.load(open(path, encoding="utf-8"))
    pmids = sorted({i["id"][5:] for f in feeds.values() for i in f.get("items", []) if i.get("kind") == "paper" and i["id"].startswith("pmid:")})
    info = {}
    for n in range(0, len(pmids), 200):
        if time.time() - t0 > budget / 2:
            break
        try:
            r = get(EUTILS + "esummary.fcgi", {"db": "pubmed", "id": ",".join(pmids[n:n + 200]), "retmode": "json", **NCBI}, pubmed=True).get("result", {})
            for k, d in r.items():
                if k != "uids" and isinstance(d, dict):
                    info[k] = _pinfo(d)
        except Exception as e:
            print("paper details failed", n, e, file=sys.stderr)
    # open-access copies of papers that are not in PubMed Central, from Unpaywall
    cp = os.path.join(FEEDS, "_oa_cache.json")
    cache = json.load(open(cp, encoding="utf-8")) if os.path.exists(cp) else {}
    dois = set()
    for f in feeds.values():
        for i in f.get("items", []):
            if i.get("kind") != "paper":
                continue
            doi = (i.get("c") or {}).get("doi", "").strip().lower()
            x = info.get(i["id"][5:]) or i.get("x") or {}
            if doi and not x.get("pmc"):
                c = cache.get(doi)
                if c is None or (not c.get("u") and _age_days(c.get("d", "")) > 30):
                    dois.add(doi)

    def oa(doi):
        try:
            r = json.loads(_fetch("https://api.unpaywall.org/v2/" + urllib.parse.quote(doi) + "?email=publisher@islandnewsmedia.com", timeout=20).decode("utf-8"))
            loc = r.get("best_oa_location") or {}
            u = loc.get("url_for_landing_page") or loc.get("url") or ""
            return doi, {"d": _now()[:10], "u": u if r.get("is_oa") else "", "h": loc.get("host_type", "")}
        except Exception as e:
            code = getattr(e, "code", 0)
            return doi, ({"d": _now()[:10], "u": ""} if code == 404 else None)
    looked = 0
    todo = sorted(dois)
    with ThreadPoolExecutor(4) as ex:
        for n in range(0, len(todo), 40):
            if time.time() - t0 > budget:
                break
            for doi, c in ex.map(oa, todo[n:n + 40]):
                if c is not None:
                    cache[doi] = c
                    looked += 1
    json.dump(cache, open(cp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    flagged = 0
    for path, f in feeds.items():
        for i in f.get("items", []):
            if i.get("kind") != "paper":
                continue
            x = dict(info.get(i["id"][5:]) or i.get("x") or {"pt": []})
            x.pop("oa", None)
            doi = (i.get("c") or {}).get("doi", "").strip().lower()
            if not x.get("pmc") and doi and (cache.get(doi) or {}).get("u"):
                x["oa"] = cache[doi]["u"]
            if "Retracted Publication" in x.get("pt", []):
                flagged += 1
            i["x"] = x
        json.dump(f, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return len(info), looked, flagged


# ---------- key numbers from NCI's SEER Cancer Stat Facts ----------
SEER_MAP = [  # (type key pattern, Stat Facts page title pattern, figures cover a broader group)
    (r"^acute-lymphoblastic-leukemia", r"^acute lymphocytic", False), (r"^acute-myeloid-leukemia", r"^acute myeloid", False),
    (r"^anal-cancer$", r"^anus|^anal", False), (r"^biliary-cancer$", r"gallbladder", True), (r"^bladder-cancer$", r"bladder", False),
    (r"^bone-cancer", r"^bone", True), (r"^brain-tumors$", r"^brain", False),
    (r"^breast-cancer$", r"^female breast|^breast", False), (r"^cervical-cancer$", r"^cervi", False),
    (r"^chronic-lymphocytic-leukemia", r"^chronic lymphocytic", False), (r"^chronic-myelogenous-leukemia", r"^chronic myeloid", False),
    (r"^(colon|rectal)-cancer$", r"^colo", True), (r"^endometrial-cancer$", r"^uter|^corpus|endometri", True),
    (r"^esophageal-cancer$", r"^esophag", False), (r"^follicular-lymphoma$", r"^follicular", False),
    (r"^(hepatocellular-carcinoma-hcc|intrahepatic-cholangiocarcinoma-icc)$", r"^liver", True),
    (r"^liver-cancer$", r"^liver", False), (r"^hodgkin-lymphoma$", r"^hodgkin", False),
    (r"^kidney-cancer$", r"^kidney", False), (r"^melanoma$", r"^melanoma", False),
    (r"^mesothelioma$", r"mesothel", False), (r"^mouth-oral-cavity-cancer$", r"^oral cavity", True),
    (r"^multiple-myeloma$", r"myeloma", False), (r"^myelodysplastic", r"myelodysplastic", False), (r"^mantle-cell-lymphoma$", r"^mantle", False),
    (r"^marginal-zone-lymphoma$", r"^marginal", False), (r"^non-hodgkin-lymphoma$", r"^non-hodgkin", False),
    (r"^(non-small-cell-lung-cancer|small-cell-lung-cancer|egfr-mutant-lung-cancer)$", r"^lung", True),
    (r"^ovarian-cancer$", r"^ovar", False), (r"^pancreatic-cancer$", r"^pancrea", False),
    (r"^penile-cancer$", r"^penis|^penile", False), (r"^prostate-cancer$", r"^prostate", False),
    (r"^soft-tissue-sarcoma$", r"^soft tissue", False), (r"^stomach-gastric-cancer$", r"^stomach", False),
    (r"^testicular-cancer$", r"^testi", False), (r"^throat-laryngeal-cancer$", r"^laryn", False),
    (r"^thyroid-cancer$", r"^thyroid", False), (r"^vaginal-cancer$", r"^vagin", False), (r"^vulvar-cancer$", r"^vulv", False),
    (r"^(relapsed-)?childhood-.*(astrocytoma|glioma|medulloblastoma|ependymoma|craniopharyngioma|germinoma|choroid|teratoid|ganglioglioma|neuroectodermal|brain)", r"^childhood brain", True),
    (r"^(relapsed-)?(childhood-)?(acute-lymphoblastic|acute-myeloid|.*leukemia)", r"^childhood leukemia", True)]
SEER_FALLBACK = {"Prostate Cancer": "prost", "Female Breast Cancer": "breast", "Lung and Bronchus Cancer": "lungb", "Colorectal Cancer": "colorect",
                 "Pancreatic Cancer": "pancreas", "Ovarian Cancer": "ovary", "Melanoma of the Skin": "melan", "Thyroid Cancer": "thyro",
                 "Kidney and Renal Pelvis Cancer": "kidrp", "Bladder Cancer": "urinb", "Liver and Intrahepatic Bile Duct Cancer": "livibd",
                 "Stomach Cancer": "stomach", "Esophageal Cancer": "esoph", "Brain and Other Nervous System Cancer": "brain",
                 "Hodgkin Lymphoma": "hodg", "Non-Hodgkin Lymphoma": "nhl", "Myeloma": "mulmy", "Acute Myeloid Leukemia": "amyl",
                 "Acute Lymphocytic Leukemia": "alyl", "Chronic Lymphocytic Leukemia": "clyl", "Chronic Myeloid Leukemia": "cmyl",
                 "Cervical Cancer": "cervix", "Uterine Cancer": "corp", "Testicular Cancer": "testis", "Laryngeal Cancer": "laryn",
                 "Oral Cavity and Pharynx Cancer": "oralcav", "Soft Tissue including Heart Cancer": "soft", "Bone and Joint Cancer": "bones",
                 "Anal Cancer": "anus", "Vulvar Cancer": "vulva", "Vaginal Cancer": "vagina"}


def _seer_page(url):
    import re, html as H
    txt = H.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", _fetch(url, timeout=40).decode("utf-8", "replace"), flags=re.S | re.I)))
    txt = re.sub(r"\s+", " ", txt.replace("\xa0", " "))
    f = {}
    m = re.search(r"Estimated New Cases in (\d{4})\s*([\d,]{2,})", txt)
    if m:
        f["new"] = [m.group(1), m.group(2)]
    m = re.search(r"% of All New Cancer Cases\s*([\d.]+%)", txt)
    if m:
        f["pnew"] = m.group(1)
    m = re.search(r"Estimated Deaths in (\d{4})\s*([\d,]{2,})", txt)
    if m:
        f["deaths"] = [m.group(1), m.group(2)]
    m = re.search(r"5-Year Relative Survival\s*([\d.]+%)\s*(\d{4}\s*[–-]\s*\d{4})?", txt)
    if m:
        f["surv"] = [m.group(1), (m.group(2) or "").replace(" ", "")]
    m = re.search(r"\b(\d{2})\s*Median Age\s*At Diagnosis", txt, re.I) or re.search(r"Median Age\s*At Diagnosis\s*(\d{2})\b(?!\s*\d)(?!\s*[–-])", txt, re.I)
    if m:
        f["median"] = m.group(1)
    m = re.search(r"The rate of new cases of [^.]{3,80}? was ([\d.]+) per 100,000 ([a-z ]{3,20}?) per year", txt)
    if m:
        f["rate"] = [m.group(1), m.group(2).strip()]
    m = re.search(r"is most frequently diagnosed among ([^.]{5,80})\.", txt)
    if m:
        f["common"] = m.group(1).strip()
    return f


def build_seer():
    import re, html as H
    sp = os.path.join(FEEDS, "_seer.json")
    old = json.load(open(sp, encoding="utf-8")) if os.path.exists(sp) else {}
    if old.get("fetched") and _age_days(old["fetched"]) < 30 and old.get("types") and old.get("v", 0) >= 2:
        return len(old["types"])
    pages = {}
    try:
        idx = _fetch("https://seer.cancer.gov/statfacts/", timeout=40).decode("utf-8", "replace")
        for href, txt in re.findall(r'<a[^>]+href="([^"]*?(?:statfacts/)?html/[a-z0-9_]+\.html)"[^>]*>(.*?)</a>', idx, re.S | re.I):
            name = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", txt))).strip()
            if name and len(name) < 90:
                url = urllib.parse.urljoin("https://seer.cancer.gov/statfacts/", href)
                pages.setdefault(name, url)
    except Exception as e:
        print("SEER index failed", e, file=sys.stderr)
    if len(pages) < 10:
        pages = {n: "https://seer.cancer.gov/statfacts/html/" + s + ".html" for n, s in SEER_FALLBACK.items()}
    stats, out = {}, {}
    for t in TYPES:
        for kp, tp, broader in SEER_MAP:
            if not re.search(kp, t["k"]):
                continue
            name = next((n for n in pages if re.search(tp, n.lower())), None)
            if not name:
                break
            if name not in stats:
                try:
                    stats[name] = _seer_page(pages[name])
                except Exception as e:
                    print("SEER page failed", name, e, file=sys.stderr)
                    stats[name] = {}
                time.sleep(0.5)
            if stats[name]:
                out[t["k"]] = dict(stats[name], name=name, url=pages[name], broader=broader)
            break
    print("SEER pages listed:", "; ".join(pages))
    json.dump({"fetched": _now(), "v": 2, "source": "NCI SEER Cancer Stat Facts", "types": out}, open(sp, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return len(out)


# ---------- expert finder: researchers publishing most on each cancer type (PubMed) ----------
def build_experts(budget=1500):
    import re
    import xml.etree.ElementTree as ET
    d = os.path.join(FEEDS, "experts")
    os.makedirs(d, exist_ok=True)
    t0 = time.time()
    done = 0
    for t in TYPES:
        path = os.path.join(d, t["k"] + ".json")
        if os.path.exists(path):
            old = json.load(open(path, encoding="utf-8"))
            if _age_days(old.get("fetched", "")) < 30 and old.get("v", 0) >= 2:
                continue
        if time.time() - t0 > budget:
            break
        term = "(" + " OR ".join(f'"{p}"[tiab]' for p in t["q"]) + ")"
        if t.get("ped"):
            term += " AND " + PED
        try:
            s = get(EUTILS + "esearch.fcgi", {"db": "pubmed", "term": term + " AND journal article[pt] NOT preprint[pt] NOT retracted publication[pt]",
                                              "datetype": "pdat", "reldate": 1095, "sort": "relevance", "retmax": 500, "retmode": "json", **NCBI}, pubmed=True)
            ids = s.get("esearchresult", {}).get("idlist", [])
            total = int(s.get("esearchresult", {}).get("count", 0) or 0)
            people = {}
            if ids:
                time.sleep(0.4)
                req = urllib.request.Request(EUTILS + "efetch.fcgi", data=urllib.parse.urlencode({"db": "pubmed", "id": ",".join(ids), "retmode": "xml", **NCBI}).encode(),
                                             headers=UA)
                with urllib.request.urlopen(req, timeout=180) as r:
                    root = ET.fromstring(r.read())
                for art in root.iter("PubmedArticle"):
                    pmid = art.findtext(".//PMID") or ""
                    y = art.findtext(".//PubDate/Year") or (art.findtext(".//PubDate/MedlineDate") or "")[:4]
                    auths = [a for a in art.findall(".//AuthorList/Author") if a.findtext("LastName")]
                    for pos, a in enumerate(auths):
                        last, fore = a.findtext("LastName").strip(), (a.findtext("ForeName") or a.findtext("Initials") or "").strip()
                        if not fore:
                            continue
                        key = (last + " " + fore).lower()
                        p = people.setdefault(key, {"last": last, "fore": fore, "init": (a.findtext("Initials") or "").strip(), "n": 0, "senior": 0,
                                                    "first": 0, "y": "", "aff": "", "orcid": "", "pmids": []})
                        p["n"] += 1
                        p["pmids"].append(pmid)
                        if pos == len(auths) - 1 and len(auths) > 1:
                            p["senior"] += 1
                        if pos == 0:
                            p["first"] += 1
                        aff = (a.findtext("AffiliationInfo/Affiliation") or "").strip()
                        if aff and y >= p["y"]:
                            aff = re.sub(r"\S+@\S+", "", re.sub(r"Electronic address:.*", "", aff)).strip(" .;,")
                            p["aff"], p["y"] = aff.split(";")[0][:180], y
                        for i in a.findall("Identifier"):
                            if (i.get("Source") or "").upper() == "ORCID" and i.text:
                                p["orcid"] = re.sub(r"^https?://orcid.org/", "", i.text.strip())
            ranked = sorted(people.values(), key=lambda p: (p["n"], p["senior"]), reverse=True)
            out = []
            for p in ranked:
                if p["n"] < 2 or len(out) >= 12:
                    break
                out.append({"name": p["fore"] + " " + p["last"], "n": p["n"], "senior": p["senior"], "aff": p["aff"], "orcid": p["orcid"],
                            "url": "https://pubmed.ncbi.nlm.nih.gov/?term=" + urllib.parse.quote(f'{p["last"]} {p["init"] or p["fore"][:1]}[au] AND {term}')})
            json.dump({"fetched": _now(), "v": 2, "type": t["n"], "papers": len(ids), "total": total, "years": 3, "items": out},
                      open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
            done += 1
        except Exception as e:
            print("experts failed", t["n"], e, file=sys.stderr)
    return done


# ---------- today's top five for the front page ----------
TOP_JOURNALS = {"n engl j med", "lancet", "lancet oncol", "lancet haematol", "lancet child adolesc health", "jama", "jama oncol", "jama pediatr", "bmj",
                "nature", "science", "cell", "nat med", "nat cancer", "nat rev clin oncol", "nat rev cancer", "cancer cell", "cancer discov",
                "j clin oncol", "ann oncol", "blood", "j natl cancer inst", "clin cancer res", "cancer res", "leukemia", "neuro oncol",
                "acta neuropathol", "sci transl med", "ca cancer j clin", "j hematol oncol", "eur urol", "j thorac oncol", "gastroenterology",
                "gut", "haematologica", "lancet gastroenterol hepatol", "lancet respir med", "nat genet", "immunity", "cancer"}


def _topj(i):
    return (i.get("c") or {}).get("j", "").replace(".", "").strip().lower() in TOP_JOURNALS


def build_top5():
    today = datetime.now(timezone.utc).date()
    iso = today.isoformat()
    picks = []
    fp = os.path.join(FEEDS, "_fda.json")
    if os.path.exists(fp):
        for i in json.load(open(fp, encoding="utf-8")).get("items", [])[:2]:
            if i.get("date") and (today - datetime.strptime(i["date"], "%Y-%m-%d").date()).days <= 21:
                picks.append({"kind": "fda", "label": "FDA approval", "title": i["title"], "url": i["url"], "date": i["date"]})
    gp = os.path.join(FEEDS, "_grants.json")
    if os.path.exists(gp):
        g = [x for x in json.load(open(gp, encoding="utf-8")).get("items", []) if x.get("close") and x["close"] >= iso and x.get("status") == "posted"]
        if g:
            x = g[0]
            picks.append({"kind": "grant", "label": "Grant deadline " + datetime.strptime(x["close"], "%Y-%m-%d").strftime("%b %-d"),
                          "title": x["title"], "url": "grants.html", "date": x["close"]})
    cp = os.path.join(ROOT, "data", "conferences.json")
    if os.path.exists(cp):
        evs = []
        for c in json.load(open(cp, encoding="utf-8")):
            for dl in c.get("dl", []) or []:
                if dl.get("d", "")[:10] >= iso:
                    evs.append((dl["d"][:10], "Deadline " + datetime.strptime(dl["d"][:10], "%Y-%m-%d").strftime("%b %-d"), dict(c, n=c.get("n", "") + ": " + dl.get("t", "abstract deadline").lower())))
            if c.get("start", "")[:10] >= iso and len(c.get("start", "")) == 10:
                evs.append((c["start"], "Meeting starts " + datetime.strptime(c["start"], "%Y-%m-%d").strftime("%b %-d"), c))
        evs.sort(key=lambda e: e[0])
        if evs and (datetime.strptime(evs[0][0], "%Y-%m-%d").date() - today).days <= 30:
            d, lab, c = evs[0]
            picks.append({"kind": "conference", "label": lab, "title": c.get("n", ""), "url": "conferences.html", "date": d})
    seen, papers = set(), []
    weight = {"Randomized Controlled Trial": 3, "Clinical Trial, Phase III": 3, "Meta-Analysis": 2, "Practice Guideline": 2, "Clinical Trial, Phase II": 1}
    for t in TYPES:
        path = os.path.join(FEEDS, t["k"] + ".json")
        if not os.path.exists(path):
            continue
        for i in json.load(open(path, encoding="utf-8")).get("items", []):
            if i.get("kind") != "paper" or i["id"] in seen or not _topj(i):
                continue
            x = i.get("x") or {}
            if set(x.get("pt", [])) & {"Retracted Publication", "Preprint", "Editorial", "Comment", "Letter", "News", "Published Erratum"}:
                continue
            age = (today - datetime.strptime(i["date"], "%Y-%m-%d").date()).days
            if age > 7:
                continue
            seen.add(i["id"])
            score = max([weight.get(p, 0) for p in x.get("pt", [])] + [0]) * 2 - age
            papers.append((score, i, t))
    papers.sort(key=lambda z: (z[0], z[1]["date"]), reverse=True)
    fda = [p for p in picks if p["kind"] == "fda"]
    if len(fda) > 1 and len(papers) >= 2:
        picks.remove(fda[1])
    for score, i, t in papers:
        if len(picks) >= 5:
            break
        picks.append({"kind": "paper", "label": "New in " + (i.get("c") or {}).get("j", "a top journal"), "title": i["title"], "url": i["url"],
                      "date": i["date"], "type": {"k": t["k"], "n": t["n"]}})
    json.dump({"updated": _now(), "items": picks[:5]}, open(os.path.join(FEEDS, "_top5.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return len(picks[:5])


def build_patient_index():
    """Short description of each cancer type for the For Patients list."""
    import re
    out = {}
    gl = {}
    for t in TYPES:
        base = re.sub(r"\s*\([^)]*\)", "", t["n"])
        base = re.sub(r"^(Rare |Relapsed )?Childhood ", "", base).strip().lower()
        g = os.path.join(FEEDS, "glossary", (base[:1] or "_") + ".json")
        if g not in gl:
            gl[g] = json.load(open(g, encoding="utf-8")) if os.path.exists(g) else {}
        d = (gl[g].get(base) or {}).get("d", "")
        if not d:
            pp = os.path.join(FEEDS, "patient", t["k"] + ".json")
            rec = json.load(open(pp, encoding="utf-8")) if os.path.exists(pp) else {}
            paras = ((rec.get("gen") or {}).get("paras") or []) + (((rec.get("mlp") or {}).get("summary")) or [])
            for x in paras:
                x = re.sub(r"^[^?]{5,90}\?(?=[A-Z])", "", x)
                if not x.startswith("• ") and not x.endswith("?") and len(x) > 60:
                    d = x
                    break
        if d:
            parts = re.split(r"(?<=[.!?])\s+", d)
            short = ""
            for sp in parts:
                if len(short) + len(sp) > 260 and short:
                    break
                short = (short + " " + sp).strip()
            out[t["k"]] = short
    json.dump({"updated": _now(), "items": out}, open(os.path.join(FEEDS, "_patient_index.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return len(out)


STEPS = [("Paper details (papers, open-access lookups, retracted)", "build_paperinfo"), ("Pediatric news items", "build_pediatric"), ("Research grants (items, details fetched)", "build_grants"),
         ("NCI summaries matched", "build_pdq"), ("Plain-language summaries fetched", "build_patient"), ("Patient list descriptions", "build_patient_index"),
         ("Clinicians verified", "build_clinicians"), ("FDA approvals", "build_fda"), ("Doctor questions", "build_questions"), ("NIH-funded project lists refreshed", "build_funded"), ("Key numbers (SEER) matched", "build_seer"), ("Expert lists built", "build_experts"), ("Today's top five", "build_top5"), ("Glossary terms, new lookups", "build_glossary"), ("News reader feeds", "build_rss")]


def run_steps(only=None):
    for label, fn in STEPS:
        if only and fn not in only:
            continue
        try:
            print(label + ":", globals()[fn]())
        except Exception as e:
            print(label, "failed:", e, file=sys.stderr)


def main():
    ok = fail = 0
    for t in TYPES:
        path = os.path.join(FEEDS, t["k"] + ".json")
        try:
            old = json.load(open(path, encoding="utf-8")).get("items", []) if os.path.exists(path) else []
        except Exception:
            old = []
        try:
            new = papers(t) + trials(t)
        except Exception as e:
            print(f"FAILED {t['n']}: {e}", file=sys.stderr)
            fail += 1
            continue
        merged = {i["id"]: i for i in old}
        for i in new:
            merged[i["id"]] = i  # newer record replaces older copy (e.g. a trial's latest update date)
        items = sorted(merged.values(), key=lambda i: (i["date"], i["id"]), reverse=True)[:KEEP]
        json.dump({"name": t["n"], "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "items": items},
                  open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        ok += 1
    json.dump({"updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "types": ok, "failed": fail},
              open(os.path.join(FEEDS, "_status.json"), "w"), indent=1)
    print(f"Updated {ok} cancer types, {fail} failed")
    run_steps()


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--pediatric-only"]:
        print(build_pediatric())
    elif args == ["--glossary-only"]:
        print(build_glossary())
    elif args and args[0] == "--only":
        run_steps(set(args[1:]))
    else:
        main()
