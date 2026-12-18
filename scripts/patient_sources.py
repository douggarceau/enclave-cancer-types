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
    if (nci and not nci["related"] and points.get("url") == nci["patient"]
            and points.get("secs") and nci["patient"].endswith("-pdq")):
        saved["pdq"] = dict(points, t=nci["t"])
    return saved


def seer_current(types, existing):
    kept = {}
    for t in types:
        row = existing.get(t["k"])
        pair = rule(t).get("seer")
        if row and pair and [row.get("name"), row.get("url")] == pair and not row.get("broader"):
            kept[t["k"]] = row
    return kept


def short(t, gl, rec):
    r = rule(t)
    base = re.sub(r"\s*\([^)]*\)", "", t["n"])
    base = re.sub(r"^(Rare |Relapsed )?Childhood ", "", base).strip().lower()
    d = rec.get("description") or (gl.get(base) or {}).get("d", "")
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
    s = load("_seer.json")["types"]
    if s != seer_current(types, s):
        raise ValueError("Inconsistent SEER cohort")
    if load("_patient_index.json")["items"] != patient_index(types, feeds):
        raise ValueError("Patient descriptions need rebuilding")
    return len(types)
