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
KEEP = 60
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
        out.append({"id": "pmid:" + i, "kind": "paper", "title": d["title"].strip(), "url": f"https://pubmed.ncbi.nlm.nih.gov/{i}/",
                    "date": added, "meta": (journal[:1].upper() + journal[1:]) + (" · " + d["pubdate"] if d.get("pubdate") else "")})
    return out


def trials(t):
    params = {"query.cond": " OR ".join(f'"{p}"' for p in t["q"]), "sort": "LastUpdatePostDate:desc", "pageSize": 10,
              "fields": "NCTId,BriefTitle,OverallStatus,LastUpdatePostDate,StudyFirstPostDate"}
    if t.get("ped"):
        params["aggFilters"] = "ages:child"
    r = get("https://clinicaltrials.gov/api/v2/studies", params)
    out = []
    for s in r.get("studies", []):
        p = s.get("protocolSection", {})
        nct = p.get("identificationModule", {}).get("nctId")
        title = p.get("identificationModule", {}).get("briefTitle")
        sm = p.get("statusModule", {})
        upd = sm.get("lastUpdatePostDateStruct", {}).get("date")
        first = sm.get("studyFirstPostDateStruct", {}).get("date")
        if not (nct and title and upd):
            continue
        label = "New trial" if first == upd else "Trial update"
        out.append({"id": "nct:" + nct, "kind": "trial", "title": title.strip(), "url": f"https://clinicaltrials.gov/study/{nct}",
                    "date": upd, "label": label, "meta": nct + " · " + STATUS.get(sm.get("overallStatus", ""), sm.get("overallStatus", "").replace("_", " ").title())})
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


def build_glossary(limit=6000):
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
    for w in todo:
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
    print(f"Updated {ok} cancer types, {fail} failed; pediatric news items: {build_pediatric()}")
    try:
        print("Glossary terms, new lookups:", build_glossary())
    except Exception as e:
        print("Glossary update failed:", e, file=sys.stderr)


if __name__ == "__main__":
    if sys.argv[1:] == ["--pediatric-only"]:
        print(build_pediatric())
    elif sys.argv[1:] == ["--glossary-only"]:
        print(build_glossary())
    else:
        main()
