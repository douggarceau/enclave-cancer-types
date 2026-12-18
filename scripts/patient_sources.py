"""Explicit source associations. New topics default to reference links only.

No automatic topic selection by shared words, search excerpts or parent diagnoses.
The NCI index is a reference list, not a claim of independent clinical review.
"""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "data/patient-sources.json").read_text(encoding="utf-8"))
RULES = CONFIG["topics"]
VERSION = 4


def rule(t):
    r = RULES.get(t["k"], {})
    if r and r.get("topic") != t["n"]:
        raise ValueError("Check renamed diagnosis " + t["k"])
    return r


def pdq(types):
    return {t["k"]: [rule(t)["nci"]] for t in types if rule(t).get("nci")}


def permitted(item, pair):
    return bool(item and pair and [item.get("title"), item.get("url")] == pair)


def sanitize(t, rec):
    r = rule(t)
    if rec.get("type") != t["n"]:
        raise ValueError("Wrong patient cache " + t["k"])
    saved = {"type": t["n"], "v": VERSION, "fetched": rec.get("fetched", ""), "mlp": None,
             "links": [r["resource"]] if "resource" in r else []}
    for field in ("description", "professional"):
        if r.get(field):
            saved[field] = r[field]
    if permitted(rec.get("mlp"), r.get("medline")):
        saved["mlp"] = rec["mlp"]
    if permitted(rec.get("gen"), r.get("genetics")):
        saved["gen"] = rec["gen"]
    nci = r.get("nci", {})
    points = rec.get("pdq") or {}
    notes = r.get("guideNotes")
    if notes:
        if (not nci or nci["related"] or nci["patient"] != notes["url"]
                or not notes["intro"] or not notes["points"]):
            raise ValueError("Patient guide notes require the exact NCI source for " + t["k"])
        if not saved.get("mlp") and not saved.get("gen"):
            saved["description"] = notes["intro"]
    if (nci and not nci["related"] and points.get("url") == nci["patient"]
            and points.get("secs") and nci["patient"].endswith("-pdq") and not points.get("paraphrased")):
        saved["pdq"] = dict(points, t=nci["t"])
    elif notes:
        # Some NCI patient guides now use Q&A instead of a Key Points list.
        # Keep the separately attributed overview, never a parent diagnosis.
        saved["pdq"] = {"t": nci["t"], "url": nci["patient"], "paraphrased": True,
                        "asOf": notes["checked"], "secs": [{"h": "", "pts": notes["points"]}]}
    if nci and rec.get("guideChecked") and rec.get("guideURL") == nci["patient"]:
        saved.update(guideChecked=rec["guideChecked"], guideURL=rec["guideURL"])
    return saved


def seer_current(types, existing):
    """Accept only reviewed cohorts with a matching age band and statistic policy."""
    kept = {}
    for t in types:
        key = t["k"]
        row = existing.get(key)
        cohort = rule(t).get("seer")
        if not cohort:
            continue
        child = "pediatric" in t["a"] and "adult" not in t["a"]
        url = cohort["url"]
        pediatric_url = url.endswith(("/childleuk.html", "/childbrain.html"))
        if (not re.fullmatch(r"https://seer[.]cancer[.]gov/statfacts/html/[a-z0-9]+[.]html", url)
                or not cohort["name"] or child != pediatric_url
                or cohort["ages"] != ("0–19" if child else "all")
                or not isinstance(cohort["broader"], bool) or not isinstance(cohort["survival"], bool)
                or (child and not cohort["broader"])
                or (cohort["survival"] and (child or key == "acute-lymphoblastic-leukemia-all"))):
            raise ValueError("Invalid SEER population for " + key)
        if not row or any(row.get(k) != v for k, v in cohort.items()):
            continue
        if ("surv" in row) != cohort["survival"]:
            continue
        if row.get("survival"):
            value, period = row["surv"]
            if not (re.fullmatch(r"\d+(?:[.]\d+)?%", value) and 0 <= float(value[:-1]) <= 100
                    and re.fullmatch(r"\d{4}[–-]\d{4}", period)):
                continue
        rate = row.get("rate", [])
        if (len(rate) != 3 or not re.fullmatch(r"\d+(?:[.]\d+)?", rate[0])
                or not re.fullmatch(r"\d{4}[–-]\d{4}", rate[2])
                or rate[1] not in (("children",) if child else ("women", "men", "men and women"))):
            continue
        if child and set(row) != set(cohort) | {"rate"}:
            continue
        kept[key] = row
    return kept


def short(t, gl, rec):
    r = rule(t)
    base = re.sub(r"\s*\([^)]*\)", "", t["n"])
    base = re.sub(r"^(Rare |Relapsed )?Childhood ", "", base).strip().lower()
    d = rec.get("description") or r.get("guideNotes", {}).get("intro") or (gl.get(base) or {}).get("d", "")
    if not d:
        paras = (rec.get("gen") or {}).get("paras", []) + (rec.get("mlp") or {}).get("summary", [])
        for x in paras:
            x = re.sub(r"^[^?]{5,90}\?\s*(?=[A-Z])", "", x)
            if not x.startswith("• ") and not x.endswith("?") and len(x) > 60:
                d = x
                break
    if d:
        return re.split(r"(?<=[.!?])\s+", d, maxsplit=1)[0]
    if r.get("nci"):
        return "NCI resource — " + r["nci"]["t"]
    return "See source links, questions for the care team and current research."


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=0), encoding="utf-8")


def patient_index(types, feeds):
    root = Path(feeds)
    glossary = {}
    for file in (root / "glossary").glob("*.json"):
        glossary.update(json.loads(file.read_text(encoding="utf-8")))
    return {t["k"]: short(t, glossary, sanitize(t, json.loads(
        (root / "patient" / (t["k"] + ".json")).read_text(encoding="utf-8")))) for t in types}


def validate(types, feeds):
    base = Path(feeds)
    load = lambda f: json.loads((base / f).read_text(encoding="utf-8"))
    if load("_pdq.json")["types"] != pdq(types):
        raise ValueError("NCI references changed without a source mapping")
    for t in types:
        rec = load("patient/" + t["k"] + ".json")
        if rec != sanitize(t, rec):
            raise ValueError("Unmatched source for " + t["k"])
        guide = rule(t).get("nci", {})
        points = rec.get("pdq", {}).get("secs", [])
        if (guide and not guide["related"] and guide["patient"].endswith("-pdq")
                and not any(s.get("pts") for s in points)):
            raise ValueError("Missing direct NCI guide points for " + t["k"])
        if not (rec.get("description") or (rec.get("mlp") or {}).get("summary")
                or rec.get("gen", {}).get("paras") or any(s.get("pts") for s in points)):
            raise ValueError("Missing patient information for " + t["k"])
    s = load("_seer.json")["types"]
    if s != seer_current(types, s):
        raise ValueError("Inconsistent SEER cohort")
    if load("_patient_index.json")["items"] != patient_index(types, feeds):
        raise ValueError("Patient descriptions need rebuilding")
    return len(types)
