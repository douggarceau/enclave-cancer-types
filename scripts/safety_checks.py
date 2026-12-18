"""Whole-tree safety checks run before every publication (see docs/CONTROLS.md).

Controls covered here: canonical identifiers and registry integrity (1, 2), traceable
classification of every published record (3-8), identifier and link authentication (12),
numbers and trial lifecycle (11, 14), outside-text instructions (18), generated text and
high-risk claims (13, 20), information-not-advice wording (22), machine translation notice
(23), privacy of forms (17), Version 2 parity, and the freshness report (21).
"""
import json, re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from . import controls as c, registry as r, classify as dx
else:
    import controls as c, registry as r, classify as dx

ROOT = Path(__file__).resolve().parents[1]
ACCEPT_RULES = {"specific-mention", "abstract-mention", "query-match-provisional"}
SENSITIVE_FIELD = re.compile(r'<(?:input|textarea|select)[^>]*(?:name|id)="[^"]*(?:diagnos|birth|dob|ssn|social|insurance|mrn|medical.?record|patient.?id)[^"]*"', re.I)
NOT_ADVICE = re.compile(r"not (?:give|provide) medical advice|not medical advice|does not provide medical advice", re.I)


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf8"))


def check(value, message):
    if not value:
        raise ValueError(message)


def _walk(node, url, fn):
    if isinstance(node, dict):
        url = node["url"] if isinstance(node.get("url"), str) else url
        for v in node.values():
            _walk(v, url, fn)
    elif isinstance(node, list):
        for v in node:
            _walk(v, url, fn)
    elif isinstance(node, str) and not node.startswith("http"):
        fn(node, url)


def _generated(node, name):
    if isinstance(node, dict):
        if "generatedBy" in node:
            check(c.generated_ok(node), "Unverified generated text in " + name)
        for v in node.values():
            _generated(v, name)
    elif isinstance(node, list):
        for v in node:
            _generated(v, name)


def run(types, root=ROOT):
    counts = Counter()
    doc = r.load()
    if doc:
        problems = r.check(doc)
        check(not problems, "Disease registry: " + "; ".join(problems[:3]))
        check({d["key"] for d in doc["diagnoses"]} == {t["k"] for t in types}, "Registry does not cover every diagnosis")
        counts["registryVerified"] = doc["summary"].get("verified", 0) + doc["summary"].get("partial", 0)
        counts["registryQuarantined"] = doc["summary"].get("quarantined", 0)
    version = dx.registry().version
    published, urls = set(), set()
    for t in types:
        data = read(f"feeds/{t['k']}.json")
        check(data.get("registry") == version, "Feed not classified with the current registry: " + t["k"])
        for item in data["items"]:
            cls = item.get("cls") or {}
            check(cls.get("v") == version and cls.get("rule") in ACCEPT_RULES, "Untraceable classification " + item["id"])
            check(not c.identifier_problems(item), "Identifier " + item["id"])
            check(not c.numeric_problems(item), "Numbers " + item["id"])
            check(not c.injection_signs(item.get("title"), item.get("meta")), "Outside-text instructions " + item["id"])
            if item["kind"] == "trial":
                check(not c.lifecycle(item)[0], "Trial lifecycle " + item["id"])
            published.add((t["k"], item["id"]))
            urls.add(item["url"])
            counts["classified"] += 1
    quarantine = read("feeds/_quarantine.json")["items"]
    check(not any((q["dx"], q["id"]) in published for q in quarantine), "Quarantined record published")
    counts["quarantined"] = len(quarantine)
    for path in (root / "feeds").glob("**/*.json"):
        text = path.read_text(encoding="utf8")
        if '"generatedBy"' in text:
            _generated(json.loads(text), path.name)
    for path in (root / "feeds" / "patient").glob("*.json"):
        def claim(text, url, name=path.name):
            # Quoted excerpts carry their official source link; Enclave's own words may not advise.
            check(c.claim_allowed(text, url), "High-risk claim without an official source in " + name)
            official = (urlsplit(url or "").hostname or "") in c.OFFICIAL_HOSTS
            check(official or not c.advice_phrases(text), "Personal advice wording in " + name)
        _walk(json.loads(path.read_text(encoding="utf8")), None, claim)
    for k, line in read("feeds/_patient_index.json")["items"].items():
        check(not c.high_risk(line) and not c.advice_phrases(line), "High-risk or advice wording in summary " + k)
    pages = [p for p in root.glob("*.html") if p.name != "404.html"] + [root / "original" / "index.html"]
    for page in pages:
        html = page.read_text(encoding="utf8")
        visible = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", html, flags=re.S)
        check(NOT_ADVICE.search(visible), "Information-only notice missing on " + page.name)
        check(not c.advice_phrases(visible), "Personal advice wording on " + page.name)
        check(not SENSITIVE_FIELD.search(html), "Form asks for identifying medical information on " + page.name)
        if 'id="langMenu"' in html:
            check("Translations are not checked by a medical professional" in html, "Machine translation notice missing on " + page.name)
        counts["pagesChecked"] += 1
    original = read("feeds/original/latest.json")
    check({i["url"] for i in original["items"]} == urls, "Original version out of step with the verified feeds")
    check(original.get("registry") == version, "Original version built with another registry version")
    return counts


def freshness(root=ROOT):
    """Age of every source against its limit, written to feeds/_freshness.json."""
    now = datetime.now(timezone.utc)
    rows = []

    def add(name, stamp, limit):
        age = c.age_days(stamp or "", now)
        rows.append({"source": name, "updated": stamp, "ageDays": None if age is None else round(age, 1),
                     "limitDays": limit, "stale": age is None or age > limit})
    for t in read("data/types.json"):
        add(t["k"], read(f"feeds/{t['k']}.json").get("updated"), c.FRESHNESS_DAYS["diagnosis feeds"])
    for name in ("_grants", "_fda", "_pediatric", "_top5", "_pdq", "_seer", "_patient_index"):
        p = root / "feeds" / (name + ".json")
        if p.exists():
            d = json.loads(p.read_text(encoding="utf8"))
            add(name, d.get("updated") or d.get("fetched") or d.get("checked"), c.FRESHNESS_DAYS[name])
    for kind in ("experts", "funded"):
        stamps = sorted((json.loads(p.read_text(encoding="utf8")).get("fetched") or "") for p in (root / "feeds" / kind).glob("*.json"))
        if stamps:
            add(kind + " (oldest list)", stamps[0], c.FRESHNESS_DAYS[kind])
    reg = root / "data" / "registry" / "diseases.json"
    add("disease registry", json.loads(reg.read_text(encoding="utf8")).get("built") if reg.exists() else None, c.FRESHNESS_DAYS["registry"])
    stale = [row["source"] for row in rows if row["stale"]]
    (root / "feeds" / "_freshness.json").write_text(json.dumps({"checked": now.strftime("%Y-%m-%dT%H:%MZ"), "stale": stale, "sources": rows},
                                                               ensure_ascii=False, indent=0), encoding="utf8")
    return stale
