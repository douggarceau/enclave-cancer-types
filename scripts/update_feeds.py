"""Daily feed update for Enclave cancer types.

For each cancer type in data/types.json this collects:
  - PubMed papers from the last 30 days, with longer windows for sparse diagnoses
  - clinical trials updated most recently (ClinicalTrials.gov API v2)
and merges them into feeds/<slug>.json, newest first, keeping the latest 80 items.
Every item is a real record with its own title, date and source link.
Uses only the Python standard library.
"""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone

if __package__:
    from . import classify as dx, controls, pubmed_signals as pms, registry
else:
    import classify as dx, controls, pubmed_signals as pms, registry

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


def pediatric_topic(t):
    return bool(t.get("ped")) or ("pediatric" in t.get("a", []) and "adult" not in t["a"])


def adult_title(title):
    """A conservative publication screen, never a substitute for registry age data."""
    import re
    return bool(re.search(r"\badults?\b", title, re.I) and
                not re.search(r"\b(?:child\w*|pa?ediatric\w*|adolescen\w*|infant\w*|minors?)\b", title, re.I))


def trial_years(value):
    import re
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s+(year|month|week|day|hour|minute)s?", value.strip().lower())
    if not match:
        return None
    return float(match[1]) / {"year": 1, "month": 12, "week": 365.25/7, "day": 365.25,
                              "hour": 8766, "minute": 525960}[match[2]]


def child_age_evidence(nct, title, eligibility):
    # NCI-2025-05218 explicitly requires age >=21 despite older registry indexing.
    if nct == "NCT06198296" or adult_title(title):
        return False
    if "CHILD" not in (eligibility.get("stdAges") or []):
        return False
    lo = trial_years(eligibility.get("minimumAge") or "0 Years")
    hi = trial_years(eligibility.get("maximumAge")) if eligibility.get("maximumAge") else float("inf")
    return lo is not None and hi is not None and lo <= hi and lo < 18


def adult_only(t):
    return "adult" in t.get("a", ()) and "pediatric" not in t["a"]


def child_only_title(title):
    """Screen child-focused titles even for trials enrolling adult caregivers."""
    import re
    child = r"\b(?:child(?:ren|hood)?|pa?ediatric\w*|adolescen\w*|infan\w*|newborns?|neonat\w*|minors?|boys?|girls?|juvenile|teens?|youths?)\b"
    return bool(re.search(child, title, re.I) and not re.search(r"\b(?:adults?|elderly|geriatric)\b", title, re.I))


def adult_age_evidence(eligibility):
    if not {"ADULT", "OLDER_ADULT"}.intersection(eligibility.get("stdAges") or []):
        return False
    lo = trial_years(eligibility.get("minimumAge") or "0 Years")
    hi = trial_years(eligibility.get("maximumAge")) if eligibility.get("maximumAge") else float("inf")
    return lo is not None and hi is not None and lo <= hi and hi >= 18


def _topic_pattern(t, key, value):
    import re
    normalized = re.sub(r"[‐‑‒–—−]", "-", value)
    return any(re.search(pattern, normalized, re.I) for pattern in t.get(key, ()))


def feed_item_allowed(t, item):
    """Apply the same diagnosis and age rules to fresh, retained and fallback data."""
    title = item.get("title") or ""
    trial = item.get("kind") == "trial"
    condition = item.get("matchedCondition", "") if trial else ""
    if not title or _topic_pattern(t, "reject", title) or _topic_pattern(t, "reject", condition):
        return False
    if t.get("direct") and not (_topic_pattern(t, "direct", title) or
                                (condition and condition in item.get("meta", "") and
                                 _topic_pattern(t, "direct", condition))):
        return False
    if adult_only(t) and child_only_title(title):
        return False
    if pediatric_topic(t) and adult_title(title):
        return False
    if not trial:
        return item.get("kind") == "paper" and (not pediatric_topic(t) or item.get("pediatricQuery") is True)
    eligibility = {"stdAges": item.get("ageGroups"), "minimumAge": item.get("minAge"),
                   "maximumAge": item.get("maxAge")}
    if adult_only(t):
        return adult_age_evidence(eligibility)
    if pediatric_topic(t):
        return child_age_evidence(item["id"].split(":")[-1], title, eligibility)
    return True


def purge_ineligible():
    """Remove old mismatches without changing their feed's upstream check date."""
    removed = {}
    for t in TYPES:
        path = os.path.join(FEEDS, t["k"] + ".json")
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as stream:
            data = json.load(stream)
        items = [i for i in data["items"] if feed_item_allowed(t, i)]
        if len(items) != len(data["items"]):
            removed[t["k"]] = len(data["items"]) - len(items)
            data["items"] = items
            with open(path, "w", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False, indent=0)
    return removed


def _query_terms(t, registry=False):
    # PubMed NOT is a set difference. ClinicalTrials.gov uses AND NOT.
    def terms(phrases):
        tag = "" if registry else "[tiab]"
        return "(" + " OR ".join(f'"{p}"{tag}' for p in phrases) + ")"
    term = terms(t["q"])
    if t.get("exclude"):
        term += (" AND NOT " if registry else " NOT ") + terms(t["exclude"])
    if not registry:
        if pediatric_topic(t):
            term += " AND (" + PED + " OR child[mh] OR adolescent[mh] OR infant[mh] OR boy[tiab] OR girl[tiab])"
        elif adult_only(t):
            term += " NOT ((" + PED + " OR child[mh] OR adolescent[mh] OR infant[mh]) NOT (adult*[tiab] OR adult[mh]))"
    return term


def papers(t):
    term = _query_terms(t)
    days = t["paperYears"] * 365 if t.get("paperYears") else 30
    s = get(EUTILS + "esearch.fcgi", {"db": "pubmed", "term": term, "datetype": "edat", "reldate": days,
                                      "sort": "pub_date", "retmax": 45 if t.get("direct") else 15, "retmode": "json", **NCBI}, pubmed=True)
    ids = s.get("esearchresult", {}).get("idlist")
    if not isinstance(ids, list):
        raise ValueError("Invalid PubMed search result for " + t.get("k", "unknown"))
    RAW["papers"] = RAW.get("papers", 0) + len(ids)
    if not ids:
        return []
    r = get(EUTILS + "esummary.fcgi", {"db": "pubmed", "id": ",".join(ids), "retmode": "json", **NCBI}, pubmed=True).get("result", {})
    if not any((r.get(i) or {}).get("title") for i in ids):
        raise ValueError("No PubMed summaries returned for " + t.get("k", "unknown"))
    out = []
    for i in ids:
        d = r.get(i)
        if not d or not d.get("title"):
            continue
        if not feed_item_allowed(t, {"kind": "paper", "title": d["title"], "pediatricQuery": pediatric_topic(t)}):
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
                    "date": added, "pediatricQuery": pediatric_topic(t), "meta": (journal[:1].upper() + journal[1:]) + (" · " + d["pubdate"] if d.get("pubdate") else ""), "c": cite, "x": _pinfo(d)})
    return out[:15]


OPEN = {"RECRUITING"}
_adult_filter_supported = True
_mesh_fields_supported = True
RAW = {}  # records each source returned this run, for the circuit breaker


def _trial_query(t, extra, size, with_loc):
    global _adult_filter_supported, _mesh_fields_supported
    fields = "NCTId,BriefTitle,OverallStatus,LastUpdatePostDate,StudyFirstPostDate,StdAge,MinimumAge,MaximumAge" + (",LocationCountry,LocationState,LocationStatus" if with_loc else "")
    fields += ",Condition" + (",ConditionMeshTerm" if _mesh_fields_supported else "")
    params = {"query.cond": _query_terms(t, registry=True), "sort": "LastUpdatePostDate:desc", "pageSize": size, "fields": fields, **extra}
    if pediatric_topic(t):
        params["aggFilters"] = "ages:child"
    elif adult_only(t) and _adult_filter_supported:
        params["aggFilters"] = "ages:adult older"
    endpoint = "https://clinicaltrials.gov/api/v2/studies"
    # Fallbacks for a refused request: drop the coarse adult filter (explicit age checks
    # below still apply), then the optional condition MeSH field, then both.
    variants = [params]
    if "aggFilters" in params and adult_only(t):
        variants.append({k: v for k, v in params.items() if k != "aggFilters"})
    if ",ConditionMeshTerm" in params["fields"]:
        plain = dict(params, fields=params["fields"].replace(",ConditionMeshTerm", ""))
        variants.append(plain)
        if "aggFilters" in plain and adult_only(t):
            variants.append({k: v for k, v in plain.items() if k != "aggFilters"})
    reply = None
    for n, variant in enumerate(variants):
        try:
            reply = get(endpoint, variant)
        except urllib.error.HTTPError as exc:
            if exc.code != 400 or n == len(variants) - 1:
                raise
            continue
        if "aggFilters" in params and "aggFilters" not in variant:
            _adult_filter_supported = False
        if ",ConditionMeshTerm" in params["fields"] and ",ConditionMeshTerm" not in variant["fields"]:
            _mesh_fields_supported = False
        break
    if not isinstance(reply.get("studies"), list):
        raise ValueError("Invalid trial response for " + t.get("k", "unknown"))
    return reply["studies"]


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
        age = p.get("eligibilityModule") or {}
        conditions = (p.get("conditionsModule") or {}).get("conditions") or []
        cmesh = [m.get("term") for m in ((s.get("derivedSection") or {}).get("conditionBrowseModule") or {}).get("meshes") or []
                 if isinstance(m, dict) and m.get("term")]
        if any(_topic_pattern(t, "reject", c) for c in conditions):
            continue
        condition = next((c for c in conditions if _topic_pattern(t, "direct", c)), "")
        seen.add(nct)
        st = sm.get("overallStatus", "")
        locs = []
        for l in p.get("contactsLocationsModule", {}).get("locations", []) or []:
            if st == "RECRUITING" and l.get("status") != "RECRUITING":
                continue
            k = (l.get("country") or "") + "|" + (l.get("state") or "")
            if l.get("country") and k not in locs:
                locs.append(k)
        label = "New trial" if first == upd else "Trial update"
        lo, hi = age.get("minimumAge", ""), age.get("maximumAge", "")
        bounds = " to ".join([lo, hi]) if lo and hi else ((lo + " or older") if lo else ("up to " + hi if hi else "check registry"))
        status = STATUS.get(st, st.replace("_", " ").title()) or "Status unconfirmed"
        if st == "RECRUITING":
            status = "Study recruiting" + ("" if locs else " · No recruiting location confirmed")

        item = {"id": "nct:" + nct, "kind": "trial", "title": title.strip(), "url": f"https://clinicaltrials.gov/study/{nct}",
                    "date": upd, "label": label, "st": st, "loc": locs[:150],
                    "ageGroups": age.get("stdAges", []), "minAge": lo, "maxAge": hi,
                    "meta": nct + " · " + status + " · Age range: " + bounds}
        if condition and not _topic_pattern(t, "direct", title):
            item["matchedCondition"] = condition
            item["meta"] += " · Registered condition: " + condition
        if feed_item_allowed(t, item):
            item["_signals"] = {"title": title, "conditions": conditions[:12], "mesh": cmesh, "signals": bool(conditions)}
            out.append(item)
    RAW["trials"] = RAW.get("trials", 0) + len(studies)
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
    def item_title(i):
        kind = (i.get("x") or {}).get("nk")
        if kind in pms.NOTICE_KINDS and pms.notice_kind(i["title"]) != kind:
            return "[" + pms.NOTICE_KINDS[kind] + "] " + i["title"]
        return i["title"]

    def item_category(i):
        kind = (i.get("x") or {}).get("nk")
        return f"<category>{e(pms.NOTICE_KINDS[kind])}</category>" if kind in pms.NOTICE_KINDS else ""
    items = [i for i in items if (i.get("x") or {}).get("nk") != "retracted"]
    body = "".join(f"<item><title>{e(item_title(i))}</title><link>{e(i['url'])}</link><guid isPermaLink=\"false\">{e(i['id'])}</guid>"
                   f"<pubDate>{rfc(i.get('date', ''))}</pubDate>{item_category(i)}<description>{e(i.get('meta', ''))}</description></item>" for i in items)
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
            _rss("Enclave: " + t["n"], SITE + "?topic=" + t["k"], "New research papers and clinical trial updates for " + t["n"] + ", checked daily.", items))
        n += 1
    pp = os.path.join(FEEDS, "_pediatric.json")
    if os.path.exists(pp):
        open(os.path.join(d, "_pediatric.xml"), "w", encoding="utf-8").write(
            _rss("Enclave: Pediatric Oncology News", SITE, "New pediatric cancer research papers and clinical trial updates, checked daily.",
                 json.load(open(pp, encoding="utf-8")).get("items", [])[:50]))
    gp = os.path.join(FEEDS, "_grants.json")
    if os.path.exists(gp):
        g = json.load(open(gp, encoding="utf-8")).get("items", [])
        g = sorted(g, key=lambda x: x.get("posted", ""), reverse=True)[:50]
        open(os.path.join(d, "_grants.xml"), "w", encoding="utf-8").write(
            _rss("Enclave: Research Grants", SITE, "Open and forecast cancer research funding opportunities from Grants.gov.",
                 [{"id": "grant:" + x["id"], "title": x["title"], "url": x["url"], "date": x.get("posted", ""),
                   "meta": x.get("agency", "") + (" · Closes " + x["close"] if x.get("close") else "")} for x in g]))
    fp = os.path.join(FEEDS, "_fda.json")
    if os.path.exists(fp):
        open(os.path.join(d, "_fda.xml"), "w", encoding="utf-8").write(
            _rss("Enclave: FDA cancer drug notices", SITE, "FDA oncology and hematologic malignancy approvals and safety updates.",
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
try:
    from . import patient_sources as patient
except ImportError:
    import patient_sources as patient
PATIENT_VER = patient.VERSION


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


def _clinical_page(url):
    # An indexed treatment or cohort page may move to an unrelated landing page.
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        if r.geturl().rstrip("/") != url.rstrip("/"):
            raise ValueError("clinical source redirected, review " + url)
        return r.read().decode("utf-8", "replace")


def _pdq_points(url):
    """Key points from an NCI PDQ patient summary, grouped by section."""
    import re, html as H
    page = _clinical_page(url)
    heads = [(m.start(), re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", m.group(1)))).strip()) for m in re.finditer(r"<h2[^>]*>(.*?)</h2>", page, re.S | re.I)]
    secs = []
    for m in re.finditer(r">\s*Key Points\s*<", page):
        # Keep findings attached to their own heading. A nested list in a key
        # point contains example subtypes, not a continuation of the sentence.
        chunk = re.split(r"<h[12]\b", page[m.end():m.end() + 24000], maxsplit=1, flags=re.I)[0]
        pts = []
        depth, start = 0, None
        for tag in re.finditer(r"<(/?)(ul|li)\b[^>]*>", chunk, re.I):
            closing, name = tag.group(1), tag.group(2).lower()
            if name == "ul":
                if not closing and depth == 1 and start is not None:
                    # Capture the parent text before entering a nested list.
                    pts.append(chunk[start:tag.start()])
                    start = None
                depth += -1 if closing else 1
                if depth <= 0:
                    break
            elif depth == 1:
                if not closing:
                    start = tag.end()
                elif start is not None:
                    pts.append(chunk[start:tag.start()])
                    start = None
        pts = [re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", li))).strip() for li in pts]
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


def build_patient(budget=1500):
    """Refresh only explicitly mapped references. Preserve matching records on errors."""
    root = patient.Path(FEEDS) / "patient"
    t0, done, failures = time.monotonic(), 0, []
    for t in TYPES:
        k = t["k"]
        path = root / (k + ".json")
        old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"type": t["n"]}
        saved = patient.sanitize(t, old)
        if saved != old:
            patient.save(path, saved)
        r = patient.rule(t)
        nci = r.get("nci", {})
        direct = nci and not nci["related"] and nci["patient"].endswith("-pdq")
        # A fresh MedlinePlus record does not mean we fetched a newly assigned PDQ.
        refresh_guide = direct and (not saved.get("pdq") or _age_days(saved.get("guideChecked", "")) >= 30)
        refresh_text = not saved["fetched"] or _age_days(saved["fetched"]) >= 30
        if not refresh_text and not refresh_guide:
            continue
        if time.monotonic() - t0 > budget:
            failures.append("patient refresh exceeded budget")
            break
        rec = saved.copy()
        try:
            if refresh_text and r.get("medline"):
                title = r["medline"][0]
                time.sleep(0.8)
                m = _mlp_search(title, lambda name, summary, attrs: name == title)
                if not patient.permitted(m, r["medline"]):
                    raise ValueError("MedlinePlus source changed")
                rec["mlp"] = m
            if refresh_text and r.get("genetics"):
                gen = _genetics(t)
                if not patient.permitted(gen, r["genetics"]):
                    raise ValueError("Genetics source changed")
                rec["gen"] = gen
            if refresh_guide:
                time.sleep(0.35)
                try:
                    points = _pdq_points(nci["patient"])
                    if points:
                        rec["pdq"] = {"t": nci["t"], "url": nci["patient"], "secs": points}
                    elif r.get("guideNotes"):
                        # Updated NCI Q&A pages have no list. Use the exact mapped overview.
                        rec.pop("pdq", None)
                    else:
                        raise ValueError("NCI guide format changed")
                    rec.update(guideChecked=_now(), guideURL=nci["patient"])
                except Exception as e:
                    if not saved.get("pdq"):
                        raise
                    print("Retaining dated NCI guide for", k, str(e), file=sys.stderr)
            if refresh_text:
                rec["fetched"] = _now()
            patient.save(path, patient.sanitize(t, rec))
            done += 1
        except Exception as e:
            failures.append(k + ": " + str(e))
    if failures:
        raise RuntimeError("Patient source refresh failed: " + ", ".join(failures))
    return done


def build_pdq(budget=600):
    refs = patient.pdq(TYPES)
    patient.save(os.path.join(FEEDS, "_pdq.json"), {"v": PATIENT_VER, "checked": patient.CONFIG["checked"], "types": refs})
    return len(refs)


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


# The search expansions used for research are deliberately NOT an indication
# taxonomy. Use only explicit phrases common to an FDA title and its indication.
# New or ambiguous announcements remain visible in the general FDA list.
FDA_PHRASES = {
    "acute-lymphoblastic-leukemia-all": ("acute lymphoblastic leukemia",),
    "acute-myeloid-leukemia-aml": ("acute myeloid leukemia",),
    "biliary-cancer": ("biliary tract cancer", "cholangiocarcinoma"),
    "bladder-cancer": ("bladder cancer",),
    "breast-cancer": ("breast cancer",),
    "cervical-cancer": ("cervical cancer",),
    "chronic-lymphocytic-leukemia-cll": ("chronic lymphocytic leukemia",),
    "chronic-myelogenous-leukemia-cml": ("chronic myeloid leukemia", "chronic myelogenous leukemia"),
    "colon-cancer": ("colon cancer",),
    "endometrial-cancer": ("endometrial cancer", "endometrial carcinoma"),
    "esophageal-cancer": ("esophageal cancer", "esophageal adenocarcinoma"),
    "follicular-lymphoma": ("follicular lymphoma",),
    "gastrointestinal-stromal-tumor-gist": ("gastrointestinal stromal tumor", "gastrointestinal stromal tumors"),
    "hepatocellular-carcinoma-hcc": ("hepatocellular carcinoma",),
    "hodgkin-lymphoma": ("hodgkin lymphoma",),
    "kidney-cancer": ("renal cell carcinoma", "kidney cancer"),
    "mantle-cell-lymphoma": ("mantle cell lymphoma",),
    "marginal-zone-lymphoma": ("marginal zone lymphoma",),
    "melanoma": ("melanoma",),
    "merkel-cell-carcinoma": ("merkel cell carcinoma",),
    "mesothelioma": ("mesothelioma",),
    "multiple-myeloma": ("multiple myeloma",),
    "myelodysplastic-syndromes-mds": ("myelodysplastic syndromes",),
    "non-hodgkin-lymphoma": ("non hodgkin lymphoma", "nhl"),
    "non-small-cell-lung-cancer": ("non small cell lung cancer", "nsclc"),
    "ovarian-cancer": ("ovarian cancer", "ovarian carcinoma"),
    "pancreatic-cancer": ("pancreatic adenocarcinoma", "pancreatic cancer"),
    "prostate-cancer": ("prostate cancer",),
    "rectal-cancer": ("rectal cancer",),
    "skin-cancer": ("cutaneous squamous cell carcinoma", "basal cell carcinoma"),
    "small-cell-lung-cancer": ("small cell lung cancer", "sclc"),
    "soft-tissue-sarcoma": ("soft tissue sarcoma",),
    "stomach-gastric-cancer": ("gastric cancer", "gastric adenocarcinoma"),
    "thyroid-cancer": ("thyroid cancer", "thyroid carcinoma"),
    "childhood-astrocytoma": ("astrocytoma",),
    "childhood-low-grade-gliomas": ("low grade glioma",),
    "childhood-neuroblastoma": ("neuroblastoma",),
    "childhood-oligodendroglioma": ("oligodendroglioma",),
    "childhood-pheochromocytoma-and-paraganglioma-tumors": ("pheochromocytoma", "paraganglioma"),
    "childhood-thyroid-carcinoma": ("thyroid cancer", "thyroid carcinoma"),
    "childhood-non-hodgkin-lymphoma-nhl": ("non hodgkin lymphoma", "nhl"),
}
for _fda_key in ("acute-lymphoblastic-leukemia-all", "acute-myeloid-leukemia-aml", "hodgkin-lymphoma"):
    FDA_PHRASES["childhood-" + _fda_key] = FDA_PHRASES[_fda_key]
FDA_PHRASES["childhood-chronic-myeloid-leukemia-cml"] = FDA_PHRASES["chronic-myelogenous-leukemia-cml"]


def assign_fda(item):
    """Index historical notices for discovery only. Unknowns never become approvals."""
    import re
    def words(s):
        return " " + re.sub(r"[^a-z0-9]+", " ", s.lower()).strip() + " "
    title = words(item["title"])
    # Do not use later sentences describing a prior approval to infer age.
    indication = words(re.split(r"(?<=[.])\s+(?=(?:FDA|The FDA|Previously|This |It |[A-Z][a-z]+ (?:was|is|received)))", item.get("meta", ""), maxsplit=1)[0])
    item.update(topics=[], label="FDA notice")
    if not item["url"].startswith("https://www.fda.gov/drugs/"):
        return item
    if re.search(r"\b(safety|withdrawal|withdraws|warning|boxed warning|recall|alert)\b", title):
        item["label"] = "FDA safety notice"
    elif re.search(r"\b(labeling|label update|amends|updated indication|updated indications)\b", title):
        item["label"] = "FDA labeling update"
    elif re.match(r" fda (approves |grants (?:traditional |accelerated |regular )?approval )", title):
        item["label"] = "FDA accelerated approval" if " grants accelerated approval " in title else "FDA approval"
    else:
        return item
    if item["label"] not in ("FDA approval", "FDA accelerated approval"):
        return item
    if re.search(r"\b(excluding|except|other than|not indicated|not approved|does not include)\b", title + indication):
        return item
    for key, terms in FDA_PHRASES.items():
        ped = key.startswith("childhood-")
        if not re.search(r"\b(pediatric|paediatric|children)\b" if ped else r"\badults?\b", indication):
            continue
        if ped and re.search(r"\badults? only\b|\badults? with\b", title):
            continue
        if not ped and re.search(r"\bfor (?:pediatric|paediatric|children)\b", title):
            continue
        if key == "small-cell-lung-cancer" and re.search(r"\b(?:non *(?:small|sclc)|nsclc)\b", title + indication):
            continue
        if key in ("hodgkin-lymphoma", "childhood-hodgkin-lymphoma") and re.search(r"\b(?:non *hodgkin|nhl)\b", title + indication):
            continue
        def contains(s):
            return any(" " + term + " " in s for term in terms)
        if contains(title) and contains(indication):
            # Registry subtype protection: drop the topic if the notice names an exclusive
            # sibling (e.g. non-small cell for small cell) or mentions it only in an exclusion.
            verdict = dx.classify(dx.registry(), key, {"title": item["title"], "abstract": item.get("meta", ""), "signals": True})
            if verdict["rule"] in ("subtype-protection", "subtype-conflict", "context"):
                continue
            item["topics"].append(key)
    return item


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
        if title and url.startswith("https://www.fda.gov/drugs/"):
            items.append({"id": "fda:" + url.rstrip("/").split("/")[-1][:80], "kind": "fda", "title": title, "url": url, "date": date, "meta": summ[:600]})
    if not items:
        raise RuntimeError("no approvals found on the FDA page")
    seen, out = set(), []
    for i in items:
        if i["id"] not in seen:
            seen.add(i["id"])
            out.append(assign_fda(i))
    out.sort(key=lambda i: i["date"], reverse=True)
    json.dump({"updated": _now(), "source": FDA_URL, "items": out[:300]}, open(os.path.join(FEEDS, "_fda.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return len(out)


# ---------- NIH-funded projects (NIH RePORTER) ----------
def _award_scope(t, title, abstract):
    """Require a diagnosis in the title. For child topics, tie any abstract age cue to that diagnosis."""
    import re
    import unicodedata
    def norm(value):
        value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
        return re.sub(r"[^a-z0-9]+", " ", re.sub(r"'s\b", "", value)).replace("tumour", "tumor").strip()
    child = r"\b(?:child(?:ren|hood)?|pa?ediatric(?:s)?|adolescen\w*|infants?|newborns?|neonat\w*|juvenile|teens?|youth)\b"
    adult = r"\b(?:adults?|elderly|geriatric)\b"
    terms = [re.escape(norm(term).removesuffix("s")) + "s?" for term in t["q"] if norm(term)]
    disease = re.compile(r"\b(?:" + "|".join(terms) + r")\b")
    def valid(text):
        if t["k"] in ("childhood-hodgkin-lymphoma", "hodgkin-lymphoma") and re.search(r"\b(?:non *hodgkin|nhl)\b", text):
            return False
        if t["k"] == "small-cell-lung-cancer" and re.search(r"\b(?:non *small cell|nsclc)\b", text):
            return False
        return bool(disease.search(text))
    name = norm(title)
    if not valid(name):
        return False, False
    if "pediatric" in t["a"] and "adult" not in t["a"]:
        if re.search(adult, name):
            return False, False
        if not re.search(child, name):
            for sentence in re.split(r"[.?!;\n]", abstract):
                sentence = norm(sentence)
                if re.search(child, sentence) and not re.search(adult, sentence) and valid(sentence):
                    return True, True
            return False, False
    elif "pediatric" not in t["a"] and re.search(child, name) and not re.search(adult, name):
        return False, False
    return True, False


def build_funded(budget=900):
    d = os.path.join(FEEDS, "funded")
    os.makedirs(d, exist_ok=True)
    t0 = time.time()
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("America/New_York"))
    fy = now.year + int(now.month >= 10)
    done = 0
    for t in TYPES:
        path = os.path.join(d, t["k"] + ".json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as stream:
                old = json.load(stream)
            if _age_days(old.get("fetched", "")) < 7 and old.get("v", 0) >= 3 and old.get("fiscalYear") == fy:
                continue
        if time.time() - t0 > budget:
            break
        def q():
            body = {"criteria": {"advanced_text_search": {"operator": "or", "search_field": "projecttitle",
                                                "search_text": " ".join(f'"{term}"' for term in t["q"] if term)},
                                 "fiscal_years": [fy, fy - 1], "exclude_subprojects": True},
                    "include_fields": ["ApplId", "ProjectNum", "ProjectTitle", "Organization", "PrincipalInvestigators", "FiscalYear", "AwardAmount",
                                       "AgencyIcAdmin", "AbstractText", "ProjectStartDate", "ProjectEndDate"],
                    "offset": 0, "limit": 100, "sort_field": "award_amount", "sort_order": "desc"}
            return json.loads(_fetch("https://api.reporter.nih.gov/v2/projects/search", json.dumps(body).encode(), timeout=60).decode("utf-8"))
        try:
            r = q()
            if not isinstance(r.get("results"), list):
                raise ValueError("No NIH results array")
            out = []
            for p in r["results"]:
                if not p.get("appl_id") or int(p.get("fiscal_year") or 0) not in (fy, fy - 1):
                    continue
                title = (p.get("project_title") or "").strip()
                matches, age_abstract = _award_scope(t, title, p.get("abstract_text") or "")
                if not matches:
                    continue
                org = p.get("organization") or {}
                ic = p.get("agency_ic_admin") or {}
                out.append({"id": str(p.get("appl_id", "")), "num": p.get("project_num", ""), "title": title, "pediatricAbstract": age_abstract,
                            "pis": [x.get("full_name", "").title() for x in (p.get("principal_investigators") or []) if x.get("full_name")][:4],
                            "org": (org.get("org_name") or "").title(), "city": (org.get("org_city") or "").title(), "state": org.get("org_state") or "",
                            "fy": p.get("fiscal_year"), "amount": p.get("award_amount"), "ic": ic.get("name") or ic.get("abbreviation") or "",
                            "start": (p.get("project_start_date") or "")[:10], "end": (p.get("project_end_date") or "")[:10],
                            "url": "https://reporter.nih.gov/project-details/" + str(p.get("appl_id", ""))})
            # Deduplicate project renewals by the latest FY, then award size.
            import re
            unique = {}
            for item in sorted(out, key=lambda row: (int(row["fy"]), row["amount"] or 0), reverse=True):
                num = re.sub(r"^\d", "", item.get("num") or "").split("-")[0]
                unique.setdefault(num or item["id"], item)
            out = sorted(unique.values(), key=lambda row: row["amount"] or 0, reverse=True)[:25]
            with open(path, "w", encoding="utf-8") as stream:
                json.dump({"fetched": _now(), "v": 3, "fiscalYear": fy, "type": t["n"], "total": (r.get("meta") or {}).get("total", len(out)), "items": out},
                          stream, ensure_ascii=False, indent=0)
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
        kept = []
        for i in f.get("items", []):
            if i.get("kind") != "paper":
                kept.append(i)
                continue
            prior = i.get("x") or {}
            x = dict(info.get(i["id"][5:]) or prior or {"pt": []})
            x.pop("oa", None)
            # Evidence grade, linked notices, notice kind and the article a notice concerns
            # come from the classification step.
            for keep in ("ev", "cn", "nk", "about"):
                if keep in prior:
                    x[keep] = prior[keep]
            if any(n.get("t") in ("Retraction", "Partial retraction") for n in x.get("cn", [])) and "Retracted Publication" not in x.get("pt", []):
                x["pt"] = list(x.get("pt", [])) + ["Retracted Publication"]
            # Publication types refreshed here can reveal a notice or a retraction after classification.
            kind = pms.notice_kind(i["title"], x.get("pt", []), x.get("cn", [])) or prior.get("nk", "")
            if kind == "retracted":
                flagged += 1
                continue  # withheld: retracted articles are not listed
            if kind:
                x["nk"] = kind
            else:
                x.pop("nk", None)
            doi = (i.get("c") or {}).get("doi", "").strip().lower()
            if not x.get("pmc") and doi and (cache.get(doi) or {}).get("u"):
                x["oa"] = cache[doi]["u"]
            i["x"] = x
            kept.append(i)
        f["items"] = kept
        json.dump(f, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return len(info), looked, flagged


# ---------- key numbers from NCI's SEER Cancer Stat Facts ----------
SEER_VERSION = 5


def _seer_page(url, cohort_name):
    """Reject redirects, mismatched headings, undated rates and stage-only survival."""
    import re, html as H
    page = _clinical_page(url)
    def plain(fragment):
        text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", fragment, flags=re.S | re.I)
        return " ".join(H.unescape(re.sub(r"<[^>]+>", " ", text)).split())
    def normalized(name):
        return re.sub(r"[^a-z0-9]", "", name.lower()).removeprefix("cancerstatfacts")
    heading = re.search(r"<h1\b[^>]*>(.*?)</h1>", page, flags=re.I | re.S)
    if not heading or normalized(plain(heading[1])) != normalized(cohort_name):
        raise ValueError("SEER source heading changed at " + url)
    txt = plain(page)
    f = {}
    for field, label in (("new", "New Cases"), ("deaths", "Deaths")):
        m = re.search(r"Estimated " + label + r" in (\d{4})\s*([\d,]{2,})", txt)
        if m:
            f[field] = list(m.groups())
    m = re.search(r"% of All New Cancer Cases\s*([\d.]+%)", txt)
    if m:
        f["pnew"] = m[1]
    m = re.search(r"5-Year Relative Survival\s*([\d.]+%)\s*(\d{4}\s*[–-]\s*\d{4})", txt)
    if m:
        f["surv"] = [m[1], m[2].replace(" ", "")]
    m = re.search(r"\b(\d{1,2})\s*Median Age\s*At Diagnosis", txt, re.I) or re.search(r"Median Age\s*At Diagnosis\s*(\d{1,2})\b(?!\s*\d)(?!\s*[–-])", txt, re.I)
    if m:
        f["median"] = m[1]
    m = re.search(r"The rate of new cases of [^.]{3,130}? was ([\d.]+) per 100,000 (children|men and women|men|women) per year based on (\d{4}\s*[–-]\s*\d{4}) cases", txt)
    if not m:
        raise ValueError("SEER missing dated incidence rate at " + url)
    f["rate"] = [m[1], m[2], m[3].replace(" ", "")]
    m = re.search(r"is most frequently diagnosed among ([^.]{5,80})\.", txt)
    if m:
        f["common"] = m[1].strip()
    return f


def build_seer():
    # The same SEER population can supply several explicitly named broader groups.
    path = patient.Path(FEEDS) / "_seer.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    current = patient.seer_current(TYPES, old.get("types", {}))
    keys = {t["k"] for t in TYPES if patient.rule(t).get("seer")}
    if (old.get("v") == SEER_VERSION and 0 <= _age_days(old.get("fetched", "")) < 30
            and old.get("types") == current and set(current) == keys):
        return len(current)
    pages, out = {}, {}
    for t in TYPES:
        cohort = patient.rule(t).get("seer")
        if not cohort:
            continue
        source = (cohort["url"], cohort["name"])
        if source not in pages:
            pages[source] = _seer_page(*source)
            time.sleep(0.5)
        values = pages[source].copy()
        if cohort["ages"] == "0–19":
            values = {"rate": values["rate"]}
        if not cohort["survival"]:
            values.pop("surv", None)
        out[t["k"]] = {**cohort, **values}
    if set(out) != keys or patient.seer_current(TYPES, out) != out:
        raise ValueError("SEER cohort or data mismatch")
    patient.save(path, {"fetched": _now(), "v": SEER_VERSION, "source": "NCI SEER Cancer Stat Facts", "types": out})
    return len(out)


# ---------- expert finder: researchers publishing most on each cancer type (PubMed) ----------
def _expert_pubmed_records(ids):
    """Reconcile by PMID. Only requested and returned articles enter the sample."""
    import xml.etree.ElementTree as ET

    found = {}
    def request(batch, post):
        time.sleep(0.4)
        payload = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(batch), "retmode": "xml", **NCBI})
        url = EUTILS + "efetch.fcgi"
        req = urllib.request.Request(url if post else url + "?" + payload,
                                     data=payload.encode() if post else None, headers=UA)
        _last[0] = time.time()
        with urllib.request.urlopen(req, timeout=90) as response:
            root = ET.fromstring(response.read())
        wanted = set(batch)
        for article in root.iter("PubmedArticle"):
            pmid = article.findtext("MedlineCitation/PMID")
            if pmid in wanted:
                found[pmid] = article

    def attempt(batch, post):
        try:
            request(batch, post)
        except Exception as error:
            print("PubMed author lookup:", type(error).__name__, file=sys.stderr)
            time.sleep(3)

    ids = list(dict.fromkeys(ids))
    attempt(ids, True)
    missing = [pmid for pmid in ids if pmid not in found]
    for start in range(0, len(missing), 50):
        batch = missing[start:start+50]
        attempt(batch, False)
        retry = [pmid for pmid in batch if pmid not in found]
        if retry:
            attempt(retry, True)
    # Never overwrite a good list with a substantially truncated response.
    if not found or len(found) * 100 < len(ids) * 98:
        raise ValueError("PubMed returned fewer than 98 percent of requested article IDs")
    return [found[pmid] for pmid in ids if pmid in found]


def build_experts(budget=1500):
    import re
    d = os.path.join(FEEDS, "experts")
    os.makedirs(d, exist_ok=True)
    t0 = time.time()
    done = 0
    for t in TYPES:
        path = os.path.join(d, t["k"] + ".json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as stream:
                old = json.load(stream)
            if _age_days(old.get("fetched", "")) < 30 and old.get("v", 0) >= 4:
                continue
        if time.time() - t0 > budget:
            break
        term = "(" + " OR ".join(f'"{p}"[tiab]' for p in t["q"]) + ")"
        if "pediatric" in t["a"] and "adult" not in t["a"]:
            term += " AND " + PED
        if t["k"] in ("hodgkin-lymphoma", "childhood-hodgkin-lymphoma"):
            term += ' NOT ("non-hodgkin"[tiab] OR nonhodgkin[tiab] OR NHL[tiab])'
        if t["k"] == "small-cell-lung-cancer":
            term += ' NOT ("non-small cell"[tiab] OR nonsmall[tiab] OR NSCLC[tiab])'
        try:
            s = get(EUTILS + "esearch.fcgi", {"db": "pubmed", "term": term + " AND journal article[pt] NOT preprint[pt] NOT retracted publication[pt]",
                                              "datetype": "pdat", "reldate": 1095, "sort": "relevance", "retmax": 500, "retmode": "json", **NCBI}, pubmed=True)
            if not isinstance(s.get("esearchresult", {}).get("idlist"), list):
                raise ValueError("No PubMed expert result list")
            ids = s["esearchresult"]["idlist"]
            total = int(s.get("esearchresult", {}).get("count", 0) or 0)
            people = {}
            records = _expert_pubmed_records(ids) if ids else []
            fetched = len(records)
            reg = dx.registry()
            screened = []
            for art in records:
                pmid = art.findtext("MedlineCitation/PMID") or ""
                sig = pms.one(art)
                if not sig:
                    continue
                verdict = dx.classify(reg, t["k"], {"title": sig["title"], "abstract": sig["abstract"], "keywords": sig["keywords"],
                                                    "mesh": sig["mesh"], "checkTags": sig["checkTags"], "signals": True})
                if verdict["decision"] == "accept" and not pms.notice_kind(sig["title"], sig["pubTypes"], sig["notices"]):
                    screened.append(art)
            records = screened
            if records:
                for art in records:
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
                                oid = re.sub(r"^https?://orcid.org/", "", i.text.strip()).upper()
                                if re.fullmatch(r"(?:\d{4}-){3}\d{3}[\dX]", oid):
                                    total_id = 0
                                    for digit in oid.replace("-", "")[:-1]:
                                        total_id = 2 * (total_id + int(digit))
                                    if "0123456789X"[(12 - total_id % 11) % 11] == oid[-1]:
                                        p["orcid"] = oid if p["orcid"] in ("", oid) else None
            ranked = sorted(people.values(), key=lambda p: (p["n"], p["senior"]), reverse=True)
            out = []
            for p in ranked:
                if p["n"] < 2 or len(out) >= 12:
                    break
                out.append({"name": p["fore"] + " " + p["last"], "n": p["n"], "senior": p["senior"], "aff": p["aff"], "orcid": p["orcid"] or "",
                            "url": "https://pubmed.ncbi.nlm.nih.gov/?term=" + urllib.parse.quote(f'{p["last"]} {p["init"] or p["fore"][:1]}[au] AND {term}')})
            with open(path, "w", encoding="utf-8") as stream:
                json.dump({"fetched": _now(), "v": 4, "type": t["n"], "papers": len(records), "screenedOut": fetched - len(records),
                           "registry": reg.version, "requested": len(ids), "total": total, "years": 3, "items": out},
                          stream, ensure_ascii=False, indent=0)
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
                picks.append({"kind": "fda", "label": i.get("label", "FDA notice"), "title": i["title"], "url": i["url"], "date": i["date"]})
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
            if set(x.get("pt", [])) & {"Retracted Publication", "Retraction of Publication", "Expression of Concern", "Preprint", "Editorial", "Comment", "Letter", "News", "Published Erratum"}:
                continue
            if any(n.get("t") in ("Retraction", "Partial retraction", "Expression of concern") for n in x.get("cn", [])):
                continue
            if x.get("nk") or pms.notice_kind(i["title"], x.get("pt", []), x.get("cn", [])):
                continue
            if (x.get("ev") or {}).get("g") in ("Laboratory or animal study", "Case report", "Commentary or letter"):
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
    out = patient.patient_index(TYPES, FEEDS)
    patient.save(os.path.join(FEEDS, "_patient_index.json"), {"updated": _now(), "v": PATIENT_VER, "items": out})
    return len(out)


STEPS = [("Paper details (papers, open-access lookups, retracted)", "build_paperinfo"), ("Pediatric news items", "build_pediatric"), ("Research grants (items, details fetched)", "build_grants"),
         ("NCI summaries matched", "build_pdq"), ("Plain-language summaries fetched", "build_patient"), 
         ("Clinicians verified", "build_clinicians"), ("FDA approvals", "build_fda"), ("Doctor questions", "build_questions"), ("NIH-funded project lists refreshed", "build_funded"), ("Key numbers (SEER) matched", "build_seer"), ("Expert lists built", "build_experts"), ("Today's top five", "build_top5"), ("Glossary terms, new lookups", "build_glossary"), ("Patient list descriptions", "build_patient_index"), ("Resource links checked (links, answering)", "build_resources"), ("News reader feeds", "build_rss")]


def run_steps(only=None):
    results = {}
    for label, fn in STEPS:
        if only and fn not in only:
            continue
        try:
            value = globals()[fn]()
            results[fn] = {"completed": _now(), "result": value}
            if fn == "build_experts":
                outdated = []
                for topic in TYPES:
                    with open(os.path.join(FEEDS, "experts", topic["k"] + ".json"), encoding="utf-8") as f:
                        saved = json.load(f)
                    if saved.get("v", 0) < 4 or _age_days(saved.get("fetched", "")) >= 30:
                        outdated.append(topic["k"])
                results[fn]["pending"] = outdated
            print(label + ":", value)
        except Exception as e:
            # No new data are committed if an uncaught stage failure occurs.
            print(label, "failed:", e, file=sys.stderr)
            raise
    return results


# ---------- resources for everyday readers (links only) ----------
RESOURCE_HOSTS = {"www.cancer.gov", "cancer.gov", "medlineplus.gov", "seer.cancer.gov", "www.fda.gov", "clinicaltrials.gov",
                  "www.cancer.org", "www.nccn.org", "childrensoncologygroup.org", "www.uspreventiveservicestaskforce.org", "www.cdc.gov"}
LINK_OK_DAYS = 14


def _type_links():
    """Official plain-language links for each cancer type, from sources the update already uses."""
    pdq = json.load(open(os.path.join(FEEDS, "_pdq.json"), encoding="utf-8")).get("types", {}) if os.path.exists(os.path.join(FEEDS, "_pdq.json")) else {}
    seer = json.load(open(os.path.join(FEEDS, "_seer.json"), encoding="utf-8")).get("types", {}) if os.path.exists(os.path.join(FEEDS, "_seer.json")) else {}
    out = {}
    for t in TYPES:
        links = []
        info = t.get("info") or {}
        if info.get("url"):
            links.append({"t": info.get("label", "").split(": ", 1)[-1] or t["n"], "src": "National Cancer Institute", "u": info["url"]})
        entries = pdq.get(t["k"]) or []
        for e in [e for e in entries if not e.get("related")][:3] or entries[:2]:
            if e.get("patient"):
                links.append({"t": e.get("t", "Treatment") + " (PDQ), patient version", "src": "National Cancer Institute",
                              "u": e["patient"], **({"note": "covers a related or broader group"} if e.get("related") else {})})
        pp = os.path.join(FEEDS, "patient", t["k"] + ".json")
        mlp = (json.load(open(pp, encoding="utf-8")).get("mlp") or {}) if os.path.exists(pp) else {}
        if mlp.get("url"):
            links.append({"t": mlp.get("title") or t["n"], "src": "MedlinePlus (National Library of Medicine)", "u": mlp["url"]})
        s = seer.get(t["k"]) or {}
        if s.get("url"):
            links.append({"t": "Cancer Stat Facts: " + s.get("name", t["n"]), "src": "National Cancer Institute SEER Program", "u": s["url"],
                          **({"note": "statistics for a broader group"} if s.get("broader") else {})})
        seen, kept = set(), []
        for l in links:
            parts = urllib.parse.urlsplit(l["u"])
            if l["u"] not in seen and parts.scheme == "https" and parts.hostname in RESOURCE_HOSTS:
                seen.add(l["u"])
                kept.append(l)
        out[t["k"]] = kept
    return out


def _resource_doc():
    return json.load(open(os.path.join(ROOT, "data", "resources.json"), encoding="utf-8"))


def _facility_urls():
    directory = json.load(open(os.path.join(ROOT, "data", "directory.json"), encoding="utf-8"))
    return {c["url"] for c in directory.get("centers", []) + directory.get("intl", []) if c.get("url", "").startswith("https://")}


def _base_host(url):
    h = urllib.parse.urlsplit(url).hostname or ""
    return h[4:] if h.startswith("www.") else h


def build_resources(budget=480):
    """Check every resource and facility link. A resource link is published only while it answers
    with its page; a facility link only while its site answers and the page has not disappeared
    (some hospital sites refuse automated checks but serve people, so a refusal still counts as up)."""
    from concurrent.futures import ThreadPoolExecutor
    path = os.path.join(FEEDS, "_links.json")
    state = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    urls = {l["u"] for g in _resource_doc()["groups"] for l in g["links"]}
    urls |= {l["u"] for links in _type_links().values() for l in links}
    urls = {u for u in urls if urllib.parse.urlsplit(u).scheme == "https" and urllib.parse.urlsplit(u).hostname in RESOURCE_HOSTS}
    urls = sorted(urls | _facility_urls())
    t0 = time.time()

    def probe(url):
        if time.time() - t0 > budget:
            return url, None, ""
        req = urllib.request.Request(url, headers=dict(UA, Accept="text/html,application/xhtml+xml"))
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                final = r.geturl()
                r.read(2048)
                return url, r.status, final
        except urllib.error.HTTPError as e:
            return url, e.code, ""
        except Exception:
            return url, 0, ""
    now = _now()
    ok = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        for url, code, final in ex.map(probe, urls):
            if code is None:
                continue  # out of time: keep the last result
            rec = state.get(url, {})
            req_path, fin = urllib.parse.urlsplit(url), urllib.parse.urlsplit(final or url)
            # A redirect to another site or to a home page means the page is gone.
            moved_away = bool(final) and (fin.hostname != req_path.hostname or (fin.path in ("", "/") and req_path.path not in ("", "/")))
            good = code == 200 and not moved_away
            rec.update(code=code, checked=now, final=final if final != url else "")
            if good:
                rec["lastOk"] = now
                ok += 1
            gone_home = bool(final) and _base_host(final) != _base_host(url) and fin.path in ("", "/")
            if (200 <= code < 400 or code in (401, 403, 405, 429)) and not gone_home:
                rec["lastUp"] = now
            state[url] = rec
    state = {u: state[u] for u in urls if u in state}
    patient.save(path, state)
    return len(urls), ok


def _facility_up(state, url):
    return _age_days((state.get(url) or {}).get("lastUp", "")) <= LINK_OK_DAYS


def _link_ok(state, url):
    if urllib.parse.urlsplit(url).hostname == "clinicaltrials.gov" and "/search?" in url:
        return True  # a search address on a checked site
    return _age_days((state.get(url) or {}).get("lastOk", "")) <= LINK_OK_DAYS


def resources_payload():
    path = os.path.join(FEEDS, "_links.json")
    state = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    groups = []
    for g in _resource_doc()["groups"]:
        links = [l for l in g["links"] if _link_ok(state, l["u"])]
        if links:
            groups.append({"h": g["h"], "links": links})
    types, by_type = {}, _type_links()
    for t in TYPES:
        links = [l for l in by_type[t["k"]] if _link_ok(state, l["u"])]
        links.append({"t": "Clinical trials for " + t["n"], "src": "ClinicalTrials.gov (National Library of Medicine)",
                      "u": "https://clinicaltrials.gov/search?cond=" + urllib.parse.quote(t["q"][0])})
        types[t["k"]] = links
    return {"updated": _now(), "groups": groups, "types": types}


DESIGN_TITLE = re.compile(r"\b(?:systematic review|meta-analys[ie]s|meta-analytic|umbrella review)\b", re.I)


def study_label(ev, title):
    """Study design label and its limitation, only as far as PubMed's indexing supports it."""
    g = (ev or {}).get("g")
    if not g or g == "Research article":
        return "Study design not yet verified", "PubMed has not yet indexed the study design."
    if g == "Narrative review" and DESIGN_TITLE.search(title or ""):
        return "Review (design not yet verified)", "PubMed indexes this as a review; its title describes a systematic review or meta-analysis."
    return g, " ".join(ev.get("l") or [])


SOURCES = {}  # this run's per-source results, set by main()


def source_report():
    """Last successful check of each source and how complete it was, for the research page."""
    status_path = os.path.join(FEEDS, "_status.json")
    saved = SOURCES or (json.load(open(status_path, encoding="utf-8")).get("sources", {}) if os.path.exists(status_path) else {})
    out = {}
    for name, s in saved.items():
        note = ""
        if "refreshed" in s:
            note = f"{s['refreshed']} of {s['of']} cancer types refreshed"
            if s["refreshed"] < s["of"]:
                note += "; the others keep their last verified records"
        elif "returned" in s:
            note = f"indexing returned for {s['returned']:,} of {s['requested']:,} papers"
            if s["returned"] < s["requested"]:
                note += "; papers without it are held unless their title names the cancer type"
        out[name] = {"last": s.get("lastSuccess"), "partial": bool(s.get("partial")), "note": note}
    return out


def build_original():
    """Data for Version 2 (Original Enclave, /original/) from the same verified feeds."""
    reg = dx.registry()
    out_dir = os.path.join(FEEDS, "original")
    os.makedirs(out_dir, exist_ok=True)
    names = {t["k"]: t["n"] for t in TYPES}
    groups = []
    for g in reg.doc["groups"]:
        kids = sorted((d["key"] for d in reg.doc["diagnoses"] if d["group"] == g["id"]), key=lambda k: names[k].lower())
        children = []
        for k in kids:
            d = reg.by_key[k]
            aliases = [a for a in dict.fromkeys(list(d.get("synonyms", [])) + list(d.get("abbreviations", [])))
                       if dx.fold(a).strip() != dx.fold(names[k]).strip()][:12]
            child = {"id": k, "label": names[k], "population": d["population"], "aliases": aliases,
                     "exclusive": list(d.get("exclusiveWith", []))}
            if d.get("status") not in dx.RESOLVED and not reg.version.startswith("seeds-"):
                child["held"] = "The disease registry has no verified NCI Thesaurus concept for this cancer type yet, so its listings are held."
            children.append(child)
        groups.append({"id": g["id"], "label": g["label"], "children": children})
    groups.sort(key=lambda g: g["label"].lower())
    merged, stamps = {}, []
    for t in TYPES:
        path = os.path.join(FEEDS, t["k"] + ".json")
        if not os.path.exists(path):
            continue
        feed = json.load(open(path, encoding="utf-8"))
        stamps.append(feed.get("updated", ""))
        group = reg.by_key[t["k"]]["group"]
        for i in feed.get("items", []):
            n = merged.get(i["id"])
            if n is None:
                x = i.get("x") or {}
                if i["kind"] == "paper":
                    kind = x.get("nk") or pms.notice_kind(i["title"], x.get("pt", []), x.get("cn", []))
                    if kind == "retracted":
                        continue  # never shown; screen() withholds these, this is a second barrier
                    c = i.get("c") or {}
                    au = c.get("au") or []
                    who = (au[0] + (" … " + au[-1] if len(au) > 1 else "")) if au else ""
                    ev = x.get("ev") or {}
                    label, limits = study_label(ev, i["title"])
                    n = {"date": i["date"], "kind": "paper", "trial": False, "title": i["title"], "url": i["url"],
                         "label": label, "source": c.get("j") or "PubMed",
                         "summary": " · ".join(v for v in (who, "PMID " + i["id"][5:]) if v),
                         "limits": limits, "channels": ["papers"], "topics": []}
                    if kind in pms.NOTICE_KINDS:
                        n["label"] = n["flag"] = pms.NOTICE_KINDS[kind]
                        n["limits"] = "A notice about a published article. It is not new research."
                        if x.get("about"):
                            n["about"] = "https://pubmed.ncbi.nlm.nih.gov/" + x["about"] + "/"
                    elif kind == "under-concern":
                        n["flag"] = "Expression of concern"
                    elif kind == "corrected":
                        n["flag"] = "Corrected"
                else:
                    meta = i.get("meta", "")
                    n = {"date": i["date"], "kind": "trial", "trial": True, "title": i["title"], "url": i["url"],
                         "label": i.get("label") or "Trial update", "source": i["id"][4:],
                         "summary": meta.split(" · ", 1)[1] if " · " in meta else meta,
                         "channels": ["trials"] + (["recruiting"] if i.get("st") == "RECRUITING" else []), "topics": []}
                merged[i["id"]] = n
            for k in (group, t["k"]):
                if k not in n["topics"]:
                    n["topics"].append(k)
    items = sorted(merged.values(), key=lambda n: (n["date"], n["url"]), reverse=True)
    for n in items:
        if not n.get("limits"):
            n.pop("limits", None)
    directory = json.load(open(os.path.join(ROOT, "data", "directory.json"), encoding="utf-8"))
    sites = []
    for c in directory.get("centers", []):
        sites.append({"name": c["n"], "city": c.get("city", ""), "region": c.get("st", ""), "country": c.get("country", "United States"),
                      "kind": "Research lab" if c.get("researchOnly") else "Care & research",
                      "source": "NCI-designated cancer center (" + c.get("type", "") + ")", "url": c["url"]})
    for c in directory.get("intl", []):
        sites.append({"name": c["n"], "city": c.get("city", ""), "region": "", "country": c.get("country", ""),
                      "kind": "Pediatric program" if c.get("ped") else "Care & research", "source": "International cancer center", "url": c["url"]})
    sites = [x for x in sites if controls.link_allowed(x["url"]) or x["url"].startswith("https://")]
    # Only facilities whose sites answered the daily link check in the last 14 days.
    links_path = os.path.join(FEEDS, "_links.json")
    link_state = json.load(open(links_path, encoding="utf-8")) if os.path.exists(links_path) else {}
    sites = [x for x in sites if _facility_up(link_state, x["url"])]
    updated = max(stamps) if stamps else _now()
    patient.save(os.path.join(out_dir, "topics.json"), {"registry": reg.version, "groups": groups})
    with open(os.path.join(out_dir, "latest.json"), "w", encoding="utf-8") as f:
        json.dump({"updated": updated, "registry": reg.version, "sources": source_report(),
                   "items": items}, f, ensure_ascii=False, separators=(",", ":"))
    patient.save(os.path.join(out_dir, "sites.json"), {"updated": updated, "items": sites})
    patient.save(os.path.join(out_dir, "resources.json"), resources_payload())
    return len(items)


def pubmed_signals(pmids):
    """Abstracts, MeSH terms, keywords, publication types and linked notices for each PMID."""
    found = {}
    pmids = sorted(set(pmids))
    for n in range(0, len(pmids), 200):
        batch = pmids[n:n + 200]
        for attempt in range(3):
            try:
                wait = 0.4 - (time.time() - _last[0])
                if wait > 0:
                    time.sleep(wait)
                body = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(batch), "retmode": "xml", **NCBI}).encode()
                req = urllib.request.Request(EUTILS + "efetch.fcgi", data=body, headers=UA)
                _last[0] = time.time()
                with urllib.request.urlopen(req, timeout=120) as r:
                    found.update(pms.parse(r.read(), batch))
                break
            except Exception as e:
                print("PubMed signals", n, type(e).__name__, file=sys.stderr)
                time.sleep(3 * (attempt + 1))
    return found


def _record(item, sig):
    if item["kind"] == "trial":
        return dict(item.get("_signals") or {"title": item["title"], "signals": False}, ageGroups=item.get("ageGroups") or [])
    if sig:
        return {"title": sig["title"] or item["title"], "abstract": sig["abstract"], "keywords": sig["keywords"],
                "mesh": sig["mesh"], "checkTags": sig["checkTags"], "signals": True}
    return {"title": item["title"], "signals": False}


def screen(t, items, signals, log, quarantine):
    """Registry classification, injection, identifier, number and lifecycle checks for one feed."""
    reg = dx.registry()
    kept = []
    for item in items:
        pmid = item["id"][5:] if item["kind"] == "paper" else ""
        sig = signals.get(pmid)
        rec = _record(item, sig)
        item.pop("_signals", None)
        problem = controls.identifier_problems(item) or controls.numeric_problems(item)
        signs = controls.injection_signs(item.get("title"), rec.get("abstract"), *(rec.get("conditions") or []))
        if signs:
            quarantine.append({"dx": t["k"], "id": item["id"], "title": item["title"][:200], "rule": "outside-text-instructions",
                               "why": "text addressed to an AI or a browser: " + signs[0], "date": item["date"]})
            log["quarantine"] += 1
            continue
        if problem:
            log["invalid"] += 1
            log["rules"]["invalid: " + problem] = log["rules"].get("invalid: " + problem, 0) + 1
            continue
        if item["kind"] == "trial":
            lc_problem, note = controls.lifecycle(item)
            if lc_problem:
                log["invalid"] += 1
                log["rules"]["lifecycle: " + lc_problem] = log["rules"].get("lifecycle: " + lc_problem, 0) + 1
                continue
            if note and note not in item["meta"]:
                item["meta"] += " · " + note
        if t.get("direct") and (_topic_pattern(t, "direct", item.get("title") or "") or
                                (item.get("matchedCondition") and _topic_pattern(t, "direct", item["matchedCondition"]))):
            rec = dict(rec, extraEvidence=["title:verified diagnosis pattern"])
        c = dx.classify(reg, t["k"], rec)
        log["rules"][c["decision"] + ": " + c["rule"]] = log["rules"].get(c["decision"] + ": " + c["rule"], 0) + 1
        if c["decision"] == "quarantine":
            quarantine.append({"dx": t["k"], "id": item["id"], "title": item["title"][:200], "rule": c["rule"],
                               "why": c.get("why", ""), "evidence": c.get("evidence", []), "date": item["date"]})
            log["quarantine"] += 1
            continue
        if c["decision"] != "accept":
            log["reject"] += 1
            continue
        item["cls"] = {k: v for k, v in c.items() if k in ("v", "rule", "evidence", "ncit", "age")}
        if item["kind"] == "paper":
            x = dict(item.get("x") or {"pt": []})
            if sig:
                x["ev"] = pms.grade(sig["pubTypes"], sig["mesh"], sig["checkTags"], item["title"])
                notices = [n for n in sig["notices"] if n["t"] != "Published comment"] + \
                          [n for n in sig["notices"] if n["t"] == "Published comment"][:3]
                if notices:
                    x["cn"] = notices
                else:
                    x.pop("cn", None)
                if any(n["t"] in ("Retraction", "Partial retraction") for n in notices) and "Retracted Publication" not in x.get("pt", []):
                    x["pt"] = x.get("pt", []) + ["Retracted Publication"]
                if sig.get("about"):
                    x["about"] = sig["about"][0]["pmid"]
                else:
                    x.pop("about", None)
            # Corrections and retractions: structured PubMed types and links first, the title as a fallback.
            kind = pms.notice_kind(rec.get("title") or item["title"], set(x.get("pt", [])) | set((sig or {}).get("pubTypes") or []),
                                   x.get("cn", []))
            if kind == "retracted":
                quarantine.append({"dx": t["k"], "id": item["id"], "title": item["title"][:200], "rule": "retracted-article",
                                   "why": "retracted or withdrawn; withheld from the research feeds", "date": item["date"]})
                log["quarantine"] += 1
                log["rules"]["quarantine: retracted-article"] = log["rules"].get("quarantine: retracted-article", 0) + 1
                continue
            if kind:
                x["nk"] = kind
            else:
                x.pop("nk", None)
            item["x"] = x
        log["accept"] += 1
        kept.append(item)
    return kept


def stamp(path):
    try:
        return json.load(open(path, encoding="utf-8")).get("updated")
    except Exception:
        return None


def main():
    status_path = os.path.join(FEEDS, "_status.json")
    previous = json.load(open(status_path, encoding="utf-8")) if os.path.exists(status_path) else {}
    try:
        reg_result = registry.build(budget=2400)
    except Exception as e:
        # The last verified registry stays in force; see data/registry/diseases.json.
        reg_result = {"rebuilt": False, "error": type(e).__name__ + ": " + str(e)[:300]}
        print("::warning title=Disease registry::" + reg_result["error"], file=sys.stderr)
    dx.reset()
    removed = purge_ineligible()
    if removed:
        print("Removed outdated diagnosis/age matches:", removed)
    ok = fail = 0
    retained, candidates = [], {}
    source_ok = {"PubMed": 0, "ClinicalTrials.gov": 0}
    source_failed = {"PubMed": [], "ClinicalTrials.gov": []}
    for t in TYPES:
        path = os.path.join(FEEDS, t["k"] + ".json")
        try:
            old = json.load(open(path, encoding="utf-8")).get("items", []) if os.path.exists(path) else []
        except Exception:
            old = []
        try:
            try:
                got = papers(t)
                source_ok["PubMed"] += 1
            except Exception:
                source_failed["PubMed"].append(t["k"])
                raise
            try:
                got += trials(t)
                source_ok["ClinicalTrials.gov"] += 1
            except Exception:
                source_failed["ClinicalTrials.gov"].append(t["k"])
                raise
            new = got
        except Exception as e:
            print(f"FAILED {t['n']}: {e}", file=sys.stderr)
            fail += 1
            retained.append(t["k"])
            # Keep the last published records, but re-check them against the current registry.
            candidates[t["k"]] = ([i for i in old if feed_item_allowed(t, i)], stamp(path))
            continue
        # A stale trial can retain an outdated age range or recruitment status forever.
        # Publish only this run's trials. Retain papers screened by the current query.
        merged = {i["id"]: i for i in old if i.get("kind") == "paper" and feed_item_allowed(t, i)}
        for i in new:
            if feed_item_allowed(t, i):
                merged[i["id"]] = i  # newer record replaces older copy (e.g. a trial's latest update date)
        candidates[t["k"]] = (list(merged.values()), None)
        ok += 1
    print(f"Fetched {ok} cancer types, {fail} failed")
    raw = sum(RAW.values())
    tripped = controls.breaker(previous.get("raw", 0), raw, fail, len(TYPES))
    if tripped or not ok:
        # Circuit breaker: publish nothing new; every feed keeps its last verified version.
        raise RuntimeError("Circuit breaker: " + "; ".join(tripped or ["no diagnosis refresh succeeded"]))
    pmids = {i["id"][5:] for items, _ in candidates.values() for i in items if i["kind"] == "paper"}
    signals = pubmed_signals(pmids)
    print(f"PubMed indexing fetched for {len(signals)} of {len(pmids)} papers")
    before = previous.get("sources", {})
    stamp_now = _now()
    for name in ("PubMed", "ClinicalTrials.gov"):
        SOURCES[name] = {"lastSuccess": stamp_now if source_ok[name] else (before.get(name) or {}).get("lastSuccess"),
                         "refreshed": source_ok[name], "of": len(TYPES), "failed": source_failed[name],
                         "partial": source_ok[name] < len(TYPES)}
    SOURCES["PubMed indexing"] = {"lastSuccess": stamp_now if signals else (before.get("PubMed indexing") or {}).get("lastSuccess"),
                                  "returned": len(signals), "requested": len(pmids),
                                  "missing": sorted(set(pmids) - set(signals))[:200], "partial": len(signals) < len(pmids)}
    quarantine, logs = [], {}
    for t in TYPES:
        if t["k"] not in candidates:
            continue
        log = logs[t["k"]] = {"accept": 0, "reject": 0, "quarantine": 0, "invalid": 0, "rules": {}}
        items, kept_stamp = candidates[t["k"]]
        kept = screen(t, items, signals, log, quarantine)
        items = sorted(kept, key=lambda i: (i["date"], i["id"]), reverse=True)[:KEEP]
        json.dump({"name": t["n"], "updated": kept_stamp or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                   "registry": dx.registry().version, "items": items},
                  open(os.path.join(FEEDS, t["k"] + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    quarantine.sort(key=lambda q: (q["date"], q["id"]), reverse=True)
    patient.save(os.path.join(FEEDS, "_quarantine.json"), {"updated": _now(), "registry": dx.registry().version,
                                                            "note": "Records withheld from the site because their diagnosis match was ambiguous or their text was unsafe to process.",
                                                            "items": quarantine[:2000]})
    totals = {k: sum(l[k] for l in logs.values()) for k in ("accept", "reject", "quarantine", "invalid")}
    patient.save(os.path.join(FEEDS, "_classification.json"), {"updated": _now(), "registry": dx.registry().version,
                                                                "papersWithIndexing": len(signals), "papers": len(pmids),
                                                                "totals": totals, "types": logs})
    print("Classification:", totals)
    results = run_steps()
    results["registry"] = {"completed": _now(), "result": reg_result}
    if __package__:
        from .validate_site import run_checks
        from . import static_pages
    else:
        from validate_site import run_checks
        import static_pages
    results["original"] = {"result": build_original(), "completed": _now()}
    results["sitemap"] = {"result": static_pages.build(), "completed": _now()}
    checks = run_checks()
    # Missing individual lookups retain their prior files and original dates.
    # Publish an explicit failure count only after the combined tree validates.
    status = {"updated": _now(), "types": ok, "failed": fail, "retained": retained, "raw": raw, "sources": SOURCES,
              "classification": totals, "stages": results, "validation": checks}
    patient.save(status_path, status)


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
