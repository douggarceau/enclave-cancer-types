"""Versioned, code-backed disease registry for Enclave's 151 diagnoses.

Inputs:  data/registry/seeds.json   (curated names, groups, relationships, populations)
Output:  data/registry/diseases.json (verified identifiers with their sources)

Every identifier in diseases.json is taken from an official terminology service at
build time and checked before it is accepted:

  NCI Thesaurus (NCIt)   NCI EVS REST API: exact name or synonym match, active concept
  ICD-O-3                the NCIt concept's own ICD-O-3 maps (morphology, topography, behavior)
  ICD-10-CM              the NCIt concept's own ICD-10-CM maps, each code confirmed to exist
                         in the current ICD-10-CM table (NLM Clinical Tables)
  MeSH                   NLM MeSH lookup: exact descriptor label match

Nothing is filled in from memory. A diagnosis whose NCIt concept cannot be resolved
unambiguously, or whose sources disagree, is quarantined: its identifiers are withheld
and classification falls back to its curated names only. A broad or site-only code is
recorded as such and never treated as identifying a histological subtype.

  python scripts/registry.py            rebuild (network; keeps the last verified build on failure)
  python scripts/registry.py --check    validate the stored registry offline
"""
import json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEEDS = os.path.join(ROOT, "data", "registry", "seeds.json")
OUT = os.path.join(ROOT, "data", "registry", "diseases.json")
EVS = "https://api-evsrest.nci.nih.gov/api/v1"
MESH = "https://id.nlm.nih.gov/mesh"
ICD10CM = "https://clinicaltables.nlm.nih.gov/api/icd10cm/v3/search"
UA = {"User-Agent": "enclave-cancer-types/1.0 (publisher@islandnewsmedia.com)", "Accept": "application/json"}
SCHEMA = 1
REBUILD_DAYS = 7

NCIT_CODE = re.compile(r"C\d{2,7}")
MESH_ID = re.compile(r"D\d{6,9}")
ICDO_MORPH = re.compile(r"(\d{4})/(\d)")
ICDO_TOPO = re.compile(r"C\d{2}(?:\.\d)?")
ICD10CM_CODE = re.compile(r"[A-TV-Z]\d[0-9A-Z](?:\.?[0-9A-Z]{1,4})?")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def norm(text):
    """Comparison form of a disease name: accents, case, British spellings, punctuation."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    for a, b in (("leukaemia", "leukemia"), ("tumour", "tumor"), ("oesophag", "esophag"), ("haem", "hem"),
                 ("paediatric", "pediatric"), ("anaemia", "anemia"), ("’", "'")):
        text = text.replace(a, b)
    text = re.sub(r"[‐-―−-]", " ", text)
    text = re.sub(r"'s\b", "", text)
    return re.sub(r"[^a-z0-9/+]+", " ", text).strip()


class Net:
    """Polite HTTP client that counts failures for the circuit breaker."""

    def __init__(self, pause=0.25):
        self.pause, self.last, self.calls, self.failures = pause, 0.0, 0, 0

    def get(self, url, params=None):
        wait = self.pause - (time.time() - self.last)
        if wait > 0:
            time.sleep(wait)
        full = url + ("?" + urllib.parse.urlencode(params) if params else "")
        self.calls += 1
        for attempt in range(3):
            try:
                self.last = time.time()
                with urllib.request.urlopen(urllib.request.Request(full, headers=UA), timeout=40) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code in (400, 404):
                    return None
                if attempt == 2:
                    self.failures += 1
                    return None
            except Exception:
                if attempt == 2:
                    self.failures += 1
                    return None
            time.sleep(2 * (attempt + 1))


# ---------- NCI Thesaurus ----------

def _concepts(reply):
    if isinstance(reply, dict):
        return [c for c in reply.get("concepts") or [] if isinstance(c, dict)]
    return []


def ncit_search(net, name):
    params = {"terminology": "ncit", "term": name, "type": "match", "include": "minimal,synonyms", "pageSize": 25}
    reply = net.get(EVS + "/concept/search", params)
    if reply is None:
        reply = net.get(EVS + "/concept/ncit/search", {k: v for k, v in params.items() if k != "terminology"})
    return _concepts(reply)


def pick_concept(concepts, name):
    """Exactly one concept named this way, preferring the preferred name over synonyms."""
    target = norm(name)
    by_name = [c for c in concepts if norm(c.get("name")) == target and NCIT_CODE.fullmatch(c.get("code") or "")]
    if len({c["code"] for c in by_name}) == 1:
        return by_name[0], "preferred name"
    if len(by_name) > 1:
        return None, "several concepts share this preferred name"
    by_syn = [c for c in concepts if NCIT_CODE.fullmatch(c.get("code") or "")
              and any(norm(s.get("name")) == target for s in c.get("synonyms") or [])]
    if len({c["code"] for c in by_syn}) == 1:
        return by_syn[0], "synonym"
    if len(by_syn) > 1:
        return None, "several concepts share this synonym"
    return None, "no exact match"


def ncit_concept(net, code):
    data = net.get(f"{EVS}/concept/ncit/{code}", {"include": "synonyms,properties,maps,parents"})
    if not isinstance(data, dict) or data.get("code") != code:
        data = net.get(f"{EVS}/concept/ncit/{code}", {"include": "full"})
    return data if isinstance(data, dict) and data.get("code") == code else None


def retired(concept):
    return concept.get("active") is False or any(
        str(p.get("type")) == "Concept_Status" and "Retired" in str(p.get("value"))
        for p in concept.get("properties") or [] if isinstance(p, dict))


def inherited_morphology(net, concept, levels=2):
    """ICD-O-3 morphology declared by the nearest NCIt ancestors (is-a), when the concept has none."""
    frontier, seen = [p.get("code") for p in concept.get("parents") or [] if isinstance(p, dict)], set()
    for _ in range(levels):
        found, nxt = [], []
        for code in frontier[:4]:
            if not code or code in seen or not NCIT_CODE.fullmatch(code):
                continue
            seen.add(code)
            parent = ncit_concept(net, code)
            if not parent or retired(parent):
                continue
            morph = [m for m in parse_maps(parent)[0] if m["axis"] == "morphology"]
            found += [dict(m, relation="inherited from NCIt parent " + code + " " + (parent.get("name") or "")) for m in morph]
            nxt += [p.get("code") for p in parent.get("parents") or [] if isinstance(p, dict)]
        if found:
            return found
        frontier = nxt
    return []


def parse_maps(concept):
    """ICD-O-3 and ICD-10-CM targets that the NCIt concept itself declares."""
    icdo, icd10cm = [], []
    for m in concept.get("maps") or []:
        if not isinstance(m, dict):
            continue
        term = str(m.get("targetTerminology") or m.get("targetTerminologyName") or "").upper().replace("-", "").replace("_", "")
        code = str(m.get("targetCode") or "").strip()
        entry = {"code": code, "name": m.get("targetName") or "", "relation": m.get("type") or "",
                 "termType": m.get("targetTermType") or "", "version": m.get("targetTerminologyVersion") or ""}
        if term.startswith("ICDO"):
            if ICDO_MORPH.fullmatch(code):
                icdo.append(dict(entry, axis="morphology", behavior=code[-1]))
            elif ICDO_TOPO.fullmatch(code):
                icdo.append(dict(entry, axis="topography"))
        elif term.startswith("ICD10CM") and ICD10CM_CODE.fullmatch(code):
            icd10cm.append(entry)
    for p in concept.get("properties") or []:
        if isinstance(p, dict) and "ICD-O" in str(p.get("type", "")).upper():
            code = str(p.get("value") or "").strip()
            if ICDO_MORPH.fullmatch(code) and not any(x["code"] == code for x in icdo):
                icdo.append({"code": code, "name": "", "relation": "NCIt property " + p["type"], "termType": "",
                             "version": "", "axis": "morphology", "behavior": code[-1]})
    return icdo, icd10cm


def ncit_synonyms(concept):
    out = []
    for s in concept.get("synonyms") or []:
        name = (s or {}).get("name") or ""
        if 4 <= len(name) <= 90 and not re.fullmatch(r"[A-Z0-9-]{1,3}", name):
            out.append(name)
    return list(dict.fromkeys([concept.get("name") or ""] + out))


def icd10cm_title(net, code):
    reply = net.get(ICD10CM, {"sf": "code", "terms": code, "maxList": 30, "df": "code,name"})
    if not isinstance(reply, list) or len(reply) < 4 or not isinstance(reply[3], list):
        return None
    want = code.replace(".", "").upper()
    for row in reply[3]:
        if isinstance(row, list) and len(row) >= 2 and str(row[0]).replace(".", "").upper() == want:
            return str(row[1])
    return ""  # service answered, code not in the current table


# ---------- MeSH ----------

def mesh_descriptor(net, label):
    reply = net.get(MESH + "/lookup/descriptor", {"label": label, "match": "exact", "limit": 5})
    if not isinstance(reply, list):
        return None
    hits = []
    for r in reply:
        rid = str((r or {}).get("resource") or "").rstrip("/").split("/")[-1]
        if MESH_ID.fullmatch(rid) and norm(r.get("label")) == norm(label):
            hits.append({"id": rid, "label": r.get("label")})
    return hits[0] if len({h["id"] for h in hits}) == 1 else None


def mesh_terms(net, descriptor):
    reply = net.get(MESH + "/lookup/details", {"descriptor": descriptor})
    terms = (reply or {}).get("terms") if isinstance(reply, dict) else None
    return [t.get("label") for t in terms or [] if isinstance(t, dict) and t.get("label")]


# ---------- building one diagnosis ----------

def in_ranges(code, ranges):
    head = int(code[:4])
    return any(lo <= head <= hi for lo, hi in ranges)


def build_entry(net, seed, siblings):
    key = seed["key"]
    decisions = []
    entry = {"key": key, "label": seed["label"], "group": seed["group"], "population": seed["population"],
             "specificity": seed["specificity"], "synonyms": seed["synonyms"], "abbreviations": seed["abbreviations"],
             "narrowerThan": seed["narrowerThan"], "exclusiveWith": seed["exclusiveWith"],
             "populationVariantOf": seed["populationVariantOf"], "meshNames": seed["meshNames"], "codes": {}, "verifiedSynonyms": [],
             "status": "quarantined", "decisions": decisions}

    concept, how = None, ""
    for name in seed["ncitNames"]:
        found = ncit_search(net, name)
        pick, why = pick_concept(found, name)
        if not pick and why.startswith("several"):
            # Several concepts carry the name. Keep only active, non-retired ones.
            target = norm(name)
            same = [c for c in found if norm(c.get("name")) == target] or \
                   [c for c in found if any(norm(x.get("name")) == target for x in c.get("synonyms") or [])]
            live = [d for d in (ncit_concept(net, c["code"]) for c in same[:6]) if d and not retired(d)]
            if len({d["code"] for d in live}) == 1:
                pick, why = live[0], why.replace("several concepts share", "one active concept among several with")
        decisions.append({"step": "ncit-search", "input": name, "result": pick["code"] if pick else why})
        if pick:
            concept, how = ncit_concept(net, pick["code"]), why
            if concept:
                break
    if not concept:
        decisions.append({"step": "ncit", "result": "unresolved: identifiers withheld"})
        return entry
    problems = []
    if retired(concept):
        problems.append("concept is retired")
    cname = norm(concept.get("name"))
    if seed["population"] == "pediatric" and cname.startswith("adult "):
        problems.append("adult concept for a pediatric diagnosis")
    if seed["population"] == "adult" and (cname.startswith("childhood ") or cname.startswith("pediatric ")):
        problems.append("childhood concept for an adult diagnosis")
    if concept["code"] in siblings:
        problems.append("same concept as an exclusive sibling: " + siblings[concept["code"]])
    icdo, icd10cm_maps = parse_maps(concept)
    morph = [m for m in icdo if m["axis"] == "morphology"]
    if seed["morphologyCheck"] and morph and not all(in_ranges(m["code"], seed["morphologyCheck"]) for m in morph):
        problems.append("ICD-O-3 morphology outside the expected family: " + ", ".join(m["code"] for m in morph))
    if not morph and seed["specificity"] != "category":
        # Inherited codes are kept only when they fall inside the expected histology family;
        # otherwise they are too broad to record for this diagnosis.
        inherited = inherited_morphology(net, concept)
        if seed["morphologyCheck"]:
            inherited = [m for m in inherited if in_ranges(m["code"], seed["morphologyCheck"])]
        else:
            inherited = [dict(m, broader=True) for m in inherited]
        icdo += inherited
    if problems:
        decisions.append({"step": "cross-validation", "result": "conflict: " + "; ".join(problems)})
        entry["codes"]["ncitCandidate"] = {"code": concept["code"], "name": concept.get("name"), "status": "withheld for review"}
        return entry
    entry["codes"]["ncit"] = {"code": concept["code"], "name": concept.get("name"), "matchedBy": how,
                              "version": concept.get("version") or "", "source": "NCI EVS REST API",
                              "relation": "population-specific" if cname.startswith(("childhood ", "adult ")) else
                              ("all ages" if seed["population"] != "all-ages" else "exact"),
                              "parents": [{"code": p.get("code"), "name": p.get("name")} for p in concept.get("parents") or []
                                          if isinstance(p, dict) and NCIT_CODE.fullmatch(p.get("code") or "")][:8]}
    entry["verifiedSynonyms"] = ncit_synonyms(concept)
    decisions.append({"step": "ncit", "result": concept["code"] + " " + (concept.get("name") or "")})

    if icdo:
        entry["codes"]["icdo3"] = [dict(m, source="NCIt map", identifiesSubtype=(
            m["axis"] == "morphology" and seed["specificity"] != "category" and not m.get("broader")
            and (not seed["morphologyCheck"] or in_ranges(m["code"], seed["morphologyCheck"]))))
            for m in icdo]
    else:
        decisions.append({"step": "icd-o-3", "result": "NCIt declares no ICD-O-3 map: not recorded"})
    cm = []
    for m in icd10cm_maps:
        title = icd10cm_title(net, m["code"])
        if title is None:
            decisions.append({"step": "icd-10-cm", "input": m["code"], "result": "table unavailable: not recorded"})
            continue
        if title == "":
            decisions.append({"step": "icd-10-cm", "input": m["code"], "result": "not in current ICD-10-CM: rejected"})
            continue
        specific = any(norm(s) and norm(s) in norm(title) for s in seed["synonyms"] + entry["verifiedSynonyms"])
        cm.append({"code": m["code"], "title": title, "relation": m["relation"], "source": "NCIt map, confirmed in ICD-10-CM",
                   "identifiesSubtype": bool(specific and seed["specificity"] == "disease")})
    if cm:
        entry["codes"]["icd10cm"] = cm
    elif not icd10cm_maps:
        decisions.append({"step": "icd-10-cm", "result": "NCIt declares no ICD-10-CM map: not recorded"})

    for label in seed["meshNames"]:
        hit = mesh_descriptor(net, label)
        decisions.append({"step": "mesh", "input": label, "result": hit["id"] if hit else "no exact descriptor"})
        if hit:
            terms = mesh_terms(net, hit["id"])
            shared = sorted({norm(t) for t in terms + [hit["label"]]} & {norm(s) for s in entry["verifiedSynonyms"] + seed["synonyms"]})
            relation = "exact" if shared and seed["specificity"] != "category" else "broader or related"
            entry["codes"].setdefault("mesh", []).append({"id": hit["id"], "label": hit["label"], "relation": relation,
                                                          "sharedTerms": shared[:6], "source": "NLM MeSH lookup",
                                                          "identifiesSubtype": relation == "exact"})
    entry["status"] = "verified" if entry["codes"].get("mesh") else "partial"
    if entry["status"] == "partial":
        decisions.append({"step": "status", "result": "NCIt verified; no MeSH descriptor confirmed"})
    return entry


def load(path=OUT):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return None


def seeds():
    with open(SEEDS, encoding="utf-8") as f:
        return json.load(f)


def needs_rebuild(current, seed_doc):
    if not current or current.get("schema") != SCHEMA or current.get("seedVersion") != seed_doc["version"]:
        return True
    if {d["key"] for d in current.get("diagnoses", [])} != {d["key"] for d in seed_doc["diagnoses"]}:
        return True
    try:
        built = datetime.strptime(current["built"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
    except Exception:
        return True
    return (datetime.now(timezone.utc) - built).days >= REBUILD_DAYS


def bump(version, changed):
    major, minor, patch = (int(x) for x in (version or "1.0.0").split("."))
    return f"{major}.{minor + 1}.0" if changed else f"{major}.{minor}.{patch + 1}"


def build(budget=900, force=False):
    seed_doc = seeds()
    current = load()
    if not force and not needs_rebuild(current, seed_doc):
        return {"rebuilt": False, "version": current["version"]}
    net, t0 = Net(), time.time()
    out, codes = [], {}
    for seed in seed_doc["diagnoses"]:
        if time.time() - t0 > budget:
            raise TimeoutError("registry build exceeded its time budget; last verified build retained")
        siblings = {codes[s]: s for s in seed["exclusiveWith"] if s in codes}
        entry = build_entry(net, seed, siblings)
        if entry["codes"].get("ncit"):
            codes[seed["key"]] = entry["codes"]["ncit"]["code"]
        out.append(entry)
    # Circuit breaker: an unreachable service must not wipe verified identifiers.
    if net.calls and net.failures / net.calls > 0.2:
        raise ConnectionError(f"{net.failures} of {net.calls} terminology requests failed; last verified build retained")
    if current and sum(1 for e in out if e["status"] != "quarantined") < 0.5 * sum(1 for e in current["diagnoses"] if e["status"] != "quarantined"):
        raise ValueError("verified diagnoses fell by more than half; last verified build retained")
    old = {e["key"]: e.get("codes") for e in (current or {}).get("diagnoses", [])}
    changed = sorted(e["key"] for e in out if old.get(e["key"]) != e["codes"])
    doc = {"schema": SCHEMA, "seedVersion": seed_doc["version"],
           "version": bump((current or {}).get("version", "1.0.0") if current else "0.9.0", bool(changed)),
           "previousVersion": (current or {}).get("version"), "built": now(), "groups": seed_doc["groups"],
           "sources": {"ncit": EVS, "mesh": MESH, "icd10cm": ICD10CM},
           "summary": {s: sum(1 for e in out if e["status"] == s) for s in ("verified", "partial", "quarantined")},
           "changedSinceLastBuild": changed, "diagnoses": out}
    problems = check(doc)
    if problems:
        raise ValueError("registry failed validation: " + "; ".join(problems[:5]))
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    os.replace(tmp, OUT)
    return {"rebuilt": True, "version": doc["version"], **doc["summary"], "changed": len(changed), "requests": net.calls}


def check(doc):
    """Offline invariants. Used before saving and by the daily site validation."""
    problems = []
    seen_ncit = {}
    for e in doc.get("diagnoses", []):
        c = e.get("codes", {})
        if e["status"] == "quarantined" and any(k in c for k in ("ncit", "icdo3", "icd10cm", "mesh")):
            problems.append(e["key"] + ": quarantined entry publishes identifiers")
        n = c.get("ncit")
        if n:
            if not NCIT_CODE.fullmatch(n.get("code", "")) or n.get("source") != "NCI EVS REST API":
                problems.append(e["key"] + ": malformed or unsourced NCIt code")
            other = seen_ncit.get(n["code"])
            if other and other in e.get("exclusiveWith", []):
                problems.append(e["key"] + ": shares an NCIt concept with exclusive sibling " + other)
            seen_ncit.setdefault(n["code"], e["key"])
        elif e["status"] != "quarantined":
            problems.append(e["key"] + ": status without an NCIt code")
        for m in c.get("icdo3", []):
            if not (ICDO_MORPH.fullmatch(m["code"]) or ICDO_TOPO.fullmatch(m["code"])) or m.get("source") != "NCIt map":
                problems.append(e["key"] + ": malformed ICD-O-3 code")
            if m["axis"] == "topography" and m.get("identifiesSubtype"):
                problems.append(e["key"] + ": topography marked as identifying a subtype")
        for m in c.get("icd10cm", []):
            if not ICD10CM_CODE.fullmatch(m["code"]) or not m.get("title"):
                problems.append(e["key"] + ": unconfirmed ICD-10-CM code")
            if e["specificity"] == "category" and m.get("identifiesSubtype"):
                problems.append(e["key"] + ": category code marked as identifying a subtype")
        for m in c.get("mesh", []):
            if not MESH_ID.fullmatch(m["id"]):
                problems.append(e["key"] + ": malformed MeSH id")
    return problems


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        doc = load()
        print(json.dumps(check(doc) if doc else ["no registry built yet"], indent=1))
    else:
        print(json.dumps(build(force="--force" in sys.argv), indent=1))
