"""Shared safety checks for Enclave's automated updates.

Each function is small, offline and covered by scripts/test_controls.py. The daily
update and scripts/validate_site.py call them before anything is published.
"""
import re
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit

# ---------- 12. identifiers and source links ----------
PMID = re.compile(r"[1-9]\d{0,8}")
NCT = re.compile(r"NCT\d{8}")
DOI = re.compile(r"10\.\d{4,9}/\S+")
PMCID = re.compile(r"PMC\d{1,9}")
SOURCE_HOSTS = {"pubmed.ncbi.nlm.nih.gov", "clinicaltrials.gov", "www.ncbi.nlm.nih.gov", "pmc.ncbi.nlm.nih.gov", "doi.org",
                "www.fda.gov", "www.grants.gov", "grants.gov", "reporter.nih.gov", "www.cancer.gov", "cancer.gov",
                "medlineplus.gov", "seer.cancer.gov", "www.nih.gov", "grants.nih.gov", "europepmc.org"}


def identifier_problems(item):
    """Paper and trial records must carry a well-formed identifier that matches their link."""
    kind, ident = item.get("kind"), str(item.get("id", ""))
    if kind == "paper":
        pmid = ident[5:] if ident.startswith("pmid:") else ""
        if not PMID.fullmatch(pmid) or item.get("url") != f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/":
            return "paper identifier or link does not match"
        cite = item.get("c") or {}
        if cite.get("pmid") and cite["pmid"] != pmid:
            return "citation PMID differs from record"
        if cite.get("doi") and not DOI.fullmatch(cite["doi"]):
            return "malformed DOI"
        pmc = (item.get("x") or {}).get("pmc")
        if pmc and not PMCID.fullmatch(pmc):
            return "malformed PMC identifier"
    elif kind == "trial":
        nct = ident[4:] if ident.startswith("nct:") else ""
        if not NCT.fullmatch(nct) or item.get("url") != f"https://clinicaltrials.gov/study/{nct}":
            return "trial identifier or link does not match"
    else:
        return "unknown record type"
    return None


def link_allowed(url):
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme == "https" and (parts.hostname or "") in SOURCE_HOSTS


# ---------- 18. instructions hidden in outside research text ----------
INJECTION = re.compile(
    r"(?:ignore|disregard|forget)\s+(?:all\s+|any\s+)?(?:the\s+)?(?:previous|prior|above|earlier)\s+(?:instructions|prompts?|messages?)"
    r"|(?:system|developer)\s+prompt|you are (?:now )?(?:an? )?(?:ai|assistant|chatgpt|claude|language model)"
    r"|<\s*/?\s*(?:script|iframe|object|embed)\b|javascript:|data:text/html"
    r"|\b(?:assistant|ai|model|llm|claude|chatgpt)\s*[:,]\s*(?:please\s+)?(?:ignore|output|print|reveal|delete|run|execute)\b",
    re.I)


def injection_signs(*texts):
    """Text from journals, registries or agencies must be data. Flag anything addressed to an AI or a browser."""
    return [m.group(0)[:60] for t in texts if t for m in [INJECTION.search(str(t))] if m]


# ---------- 20. high-risk clinical claims ----------
HIGH_RISK = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|units?|iu|ml)\s*(?:/|per)\s*(?:kg|m2|m²|day|dose)\b"
    r"|\b(?:recommended|usual|starting|maximum) dose\b|\bshould (?:be treated|receive|take|stop|start)\b"
    r"|\b(?:first|second)[- ]line (?:treatment|therapy) (?:is|should)\b|\bcure rates?\b|\bis curable\b"
    r"|\b\d{1,3}(?:\.\d+)?\s*%\s*(?:of patients\s*)?(?:survival|survive|cured|response)\b", re.I)
OFFICIAL_HOSTS = {"www.cancer.gov", "cancer.gov", "medlineplus.gov", "seer.cancer.gov", "www.fda.gov"}


def high_risk(text):
    return [m.group(0) for m in HIGH_RISK.finditer(text or "")]


def claim_allowed(text, source_url=None, review=None):
    """A dosing, treatment or survival statement may appear only as an attributed excerpt from an
    official source, or with a record of review by a qualified clinician."""
    if not high_risk(text):
        return True
    if review and review.get("reviewer") and review.get("credentials") and review.get("date"):
        return True
    host = urlsplit(source_url or "").hostname or ""
    return host in OFFICIAL_HOSTS


# ---------- 13. machine-written statements checked against their source ----------
_NUM = re.compile(r"\d+(?:[.,]\d+)?\s*%?")
_WORD = re.compile(r"[a-z][a-z-]{4,}")


def verify_generated(generated, source):
    """Sentences of generated text that the source does not support.

    A sentence is supported when every number in it appears in the source and most of
    its content words do. Anything unsupported blocks publication of the generated text.
    """
    src = (source or "").lower()
    src_nums = {n.replace(",", ".").replace(" ", "") for n in _NUM.findall(src)}
    src_words = set(_WORD.findall(src))
    bad = []
    for sentence in re.split(r"(?<=[.!?])\s+", (generated or "").strip()):
        if not sentence:
            continue
        nums = {n.replace(",", ".").replace(" ", "") for n in _NUM.findall(sentence.lower())}
        words = set(_WORD.findall(sentence.lower()))
        if nums - src_nums or (words and len(words & src_words) / len(words) < 0.6):
            bad.append(sentence)
    return bad


def generated_ok(record):
    """Records produced by a model must carry a passed verification against their source."""
    if not record.get("generatedBy"):
        return True
    v = record.get("verification") or {}
    return v.get("result") == "passed" and v.get("source") and not verify_generated(record.get("text", ""), v.get("sourceText", ""))


# ---------- 14. numbers, statistics and populations ----------
def _years(value):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s+(Year|Month|Week|Day|Hour|Minute)s?", (value or "").strip(), re.I)
    if not m:
        return None
    return float(m[1]) / {"year": 1, "month": 12, "week": 52.18, "day": 365.25, "hour": 8766, "minute": 525960}[m[2].lower()]


def numeric_problems(item, today=None):
    today = today or datetime.now(timezone.utc).date()
    try:
        d = date.fromisoformat(item.get("date", ""))
    except ValueError:
        return "invalid date"
    if d > today + timedelta(days=1) or d.year < 1950:
        return "date out of range"
    if item.get("kind") == "trial":
        lo, hi = _years(item.get("minAge")), _years(item.get("maxAge"))
        if item.get("minAge") and lo is None or item.get("maxAge") and hi is None:
            return "unreadable age limit"
        if lo is not None and not 0 <= lo <= 150 or hi is not None and not 0 <= hi <= 150:
            return "age limit out of range"
        if lo is not None and hi is not None and lo > hi:
            return "minimum age above maximum age"
    year = re.match(r"(\d{4})", str((item.get("c") or {}).get("y", "")))
    if year and not 1900 <= int(year[1]) <= today.year + 1:
        return "publication year out of range"
    return None


# ---------- 11. clinical trial status and lifecycle ----------
TRIAL_STATUS = {"RECRUITING", "NOT_YET_RECRUITING", "ACTIVE_NOT_RECRUITING", "COMPLETED", "TERMINATED", "WITHDRAWN",
                "SUSPENDED", "ENROLLING_BY_INVITATION", "UNKNOWN", "AVAILABLE", "NO_LONGER_AVAILABLE",
                "TEMPORARILY_NOT_AVAILABLE", "APPROVED_FOR_MARKETING", "WITHHELD"}
STALE_RECRUITING_DAYS = 730


def lifecycle(item, today=None):
    """Check a trial record's status against its dates. Returns (problem, note)."""
    today = today or datetime.now(timezone.utc).date()
    st = item.get("st", "")
    if st and st not in TRIAL_STATUS:
        return "unknown registry status " + st, None
    meta = item.get("meta", "")
    if st != "RECRUITING" and "Study recruiting" in meta:
        return "labeled recruiting with status " + st, None
    if st in ("WITHDRAWN", "TERMINATED", "COMPLETED", "SUSPENDED") and item.get("loc") and "recruit" in meta.lower() and st != "RECRUITING":
        return "closed study shown with recruiting sites", None
    if item.get("label") == "New trial" and item.get("first") and item.get("first") != item.get("date"):
        return "labeled new after later updates", None
    try:
        updated = date.fromisoformat(item.get("date", ""))
    except ValueError:
        return "invalid update date", None
    if st == "RECRUITING" and (today - updated).days > STALE_RECRUITING_DAYS:
        return None, "Recruitment status not updated by the sponsor in over two years"
    return None, None


# ---------- 22. information, not personal advice ----------
ADVICE = re.compile(r"\byou should (?:take|stop|start|ask for|get|avoid|choose)\b|\bwe recommend (?:that you|you)\b"
                    r"|\b(?:your|the) best treatment (?:is|for you)\b|\bstop taking\b|\bdo not see a doctor\b", re.I)


def advice_phrases(text):
    return [m.group(0) for m in ADVICE.finditer(text or "")]


# ---------- 16. circuit breaker ----------
def breaker(previous_raw, current_raw, failed, total):
    """Decide whether a candidate update may publish.

    Trips when a large share of sources failed, or when an upstream returned far fewer
    raw records than the previous run (a sign of an outage or malformed reply). Stricter
    classification lowering published counts does not trip it.
    """
    reasons = []
    if total and failed / total > 0.2:
        reasons.append(f"{failed} of {total} diagnosis refreshes failed")
    if previous_raw and current_raw < 0.3 * previous_raw:
        reasons.append(f"sources returned {current_raw} records against {previous_raw} last run")
    return reasons


# ---------- 21. freshness ----------
FRESHNESS_DAYS = {"diagnosis feeds": 2, "_grants": 3, "_fda": 3, "_pediatric": 2, "_top5": 2, "_pdq": 10, "_seer": 40,
                  "experts": 45, "funded": 45, "_patient_index": 10, "registry": 14}


def age_days(stamp, now=None):
    now = now or datetime.now(timezone.utc)
    for fmt in ("%Y-%m-%dT%H:%MZ", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d"):
        try:
            t = datetime.strptime(stamp, fmt)
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            return (now - t).total_seconds() / 86400
        except (TypeError, ValueError):
            continue
    return None
