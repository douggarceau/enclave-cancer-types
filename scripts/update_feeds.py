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


if __name__ == "__main__":
    if sys.argv[1:] == ["--pediatric-only"]:
        print(build_pediatric())
    else:
        main()
