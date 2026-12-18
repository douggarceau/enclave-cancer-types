"""PubMed indexing signals for classification, evidence grading and correction checks.

For each PMID: title, abstract, author keywords, MeSH headings and check tags,
publication types, and linked notices (retractions, errata, expressions of concern,
comments, updates) from PubMed's CommentsCorrections list. Only articles PubMed
returns for a requested PMID are used; the returned PMID must equal the request.
"""
import re
import xml.etree.ElementTree as ET

CHECK_TAGS = {"Humans", "Animals", "Male", "Female", "Child", "Child, Preschool", "Infant", "Infant, Newborn",
              "Adolescent", "Young Adult", "Adult", "Middle Aged", "Aged", "Aged, 80 and over", "Pregnancy"}
NOTICE = {"RetractionIn": "Retraction", "PartialRetractionIn": "Partial retraction", "ErratumIn": "Correction",
          "CorrectedandRepublishedIn": "Corrected and republished", "RetractedandRepublishedIn": "Retracted and republished",
          "ExpressionOfConcernIn": "Expression of concern", "CommentIn": "Published comment", "UpdateIn": "Updated version"}

# Links from a notice to the article it concerns (CommentsCorrections on the notice itself).
NOTICE_OF = {"RetractionOf": "retraction", "PartialRetractionOf": "retraction", "ErratumFor": "correction",
             "ExpressionOfConcernFor": "concern"}

# Title fallbacks for notices that PubMed has not yet indexed with a publication type.
# Anchored at the start of the title and tied to notice wording, so that research about
# retractions, or a title such as "Correction of hypocalcemia ...", is not caught.
_Q = r"(?:[\"“‘'«\[]|$)"
TITLE_RETRACTED = re.compile(r"^\W*(?:\[\s*retracted(?:\s+article)?\s*\]|retracted(?:\s+article)?\s*[:\-–—]|withdrawn\s*[:\-–—])", re.I)
TITLE_RETRACTION = re.compile(r"^\W*(?:\[\s*(?:notice of\s+)?retraction(?:\s+(?:note|notice|statement))?\s*\]|notice of retraction\b"
                              r"|retraction\s+(?:note|notice|statement)\b|retraction\s*[:\-–—]|retraction\s+(?:of|to|for)\s*" + _Q + ")", re.I)
TITLE_CONCERN = re.compile(r"^\W*(?:\[\s*(?:editorial\s+)?expression of concern\s*\]|(?:editorial\s+)?expression of concern\s*(?:[:\-–—]|(?:to|for|regarding|on|about)\b))", re.I)
TITLE_CORRECTION = re.compile(r"^\W*(?:\[\s*(?:corrigendum|erratum|correction|addendum)\s*\]|corrigend(?:um|a)\b|errat(?:um|a)\s*(?:[:\-–—]|(?:to|for)\b|$)"
                              r"|(?:author|publisher)(?:'s)?\s+correction\b|correction\s*[:\-–—]|correction\s+(?:to|for)\s*" + _Q + ")", re.I)
NOTICE_KINDS = {"retraction-notice": "Retraction notice", "concern-notice": "Expression of concern notice",
                "correction-notice": "Correction notice"}


def notice_kind(title, pub_types=(), notices=()):
    """What a PubMed record is with respect to corrections.

    retraction-notice / concern-notice / correction-notice: the record is itself a notice.
    retracted: the article has been retracted or withdrawn.
    under-concern / corrected: the article carries an expression of concern or a correction.
    "": none of these. Structured publication types and links come first; the title is a fallback."""
    pt = set(pub_types or ())
    t = title or ""
    kinds = {n.get("t") for n in notices or ()}
    if "Retraction of Publication" in pt or TITLE_RETRACTION.search(t):
        return "retraction-notice"
    if "Expression of Concern" in pt or TITLE_CONCERN.search(t):
        return "concern-notice"
    if "Published Erratum" in pt or TITLE_CORRECTION.search(t):
        return "correction-notice"
    if "Retracted Publication" in pt or TITLE_RETRACTED.search(t) or kinds & {"Retraction", "Partial retraction", "Retracted and republished"}:
        return "retracted"
    if "Expression of concern" in kinds:
        return "under-concern"
    if kinds & {"Correction", "Corrected and republished"}:
        return "corrected"
    return ""


def _text(node):
    return re.sub(r"\s+", " ", "".join(node.itertext())).strip() if node is not None else ""


def parse(xml_bytes, wanted):
    """Return {pmid: signals} for requested PMIDs only."""
    root = ET.fromstring(xml_bytes)
    wanted = set(wanted)
    out = {}
    for art in root.iter("PubmedArticle"):
        pmid = (art.findtext("MedlineCitation/PMID") or "").strip()
        if pmid in wanted:
            sig = one(art)
            if sig:
                out[pmid] = sig
    return out


def one(art):
    """Signals for one PubmedArticle element, or None if it has no valid PMID."""
    pmid = (art.findtext("MedlineCitation/PMID") or "").strip()
    if not re.fullmatch(r"\d{1,9}", pmid):
        return None
    a = art.find("MedlineCitation/Article")
    mesh = [(_text(h.find("DescriptorName")), (h.find("DescriptorName").get("UI") if h.find("DescriptorName") is not None else ""))
            for h in art.findall("MedlineCitation/MeshHeadingList/MeshHeading")]
    labels = [m[0] for m in mesh if m[0]]
    notices, about = [], []
    for cc in art.findall("MedlineCitation/CommentsCorrectionsList/CommentsCorrections"):
        kind = cc.get("RefType") or ""
        ref = (cc.findtext("PMID") or "").strip()
        ref = ref if re.fullmatch(r"\d{1,9}", ref) else ""
        if kind in NOTICE:
            notices.append({"t": NOTICE[kind], "pmid": ref})
        elif kind in NOTICE_OF and ref:
            about.append({"t": NOTICE_OF[kind], "pmid": ref})
    ids = {i.get("IdType"): (i.text or "").strip() for i in art.findall("PubmedData/ArticleIdList/ArticleId")}
    return {
        "title": _text(a.find("ArticleTitle")) if a is not None else "",
        "abstract": " ".join(_text(x) for x in (a.findall("Abstract/AbstractText") if a is not None else [])),
        "keywords": [_text(k) for k in art.findall("MedlineCitation/KeywordList/Keyword") if _text(k)],
        "mesh": [l for l in labels if l not in CHECK_TAGS],
        "meshIds": [m[1] for m in mesh if m[1]],
        "checkTags": [l for l in labels if l in CHECK_TAGS],
        "pubTypes": [_text(p) for p in (a.findall("PublicationTypeList/PublicationType") if a is not None else [])],
        "notices": notices,
        "about": about,
        "doi": ids.get("doi", ""),
        "pmc": ids.get("pmc", ""),
        "status": (art.findtext("PubmedData/PublicationStatus") or "").strip(),
    }


# ---------- evidence grading ----------
LAB = re.compile(r"\b(?:mice|mouse|murine|rats?|xenografts?|zebrafish|in vitro|cell lines?|organoids?|in silico|preclinical)\b", re.I)
OBS_MESH = {"Cohort Studies", "Retrospective Studies", "Prospective Studies", "Case-Control Studies", "Cross-Sectional Studies",
            "Follow-Up Studies", "Longitudinal Studies", "Registries"}


def grade(pub_types, mesh, check_tags, title):
    """Study type with its main limitation. Based on PubMed publication types and MeSH."""
    pt = set(pub_types or ())
    mesh, tags = set(mesh or ()), set(check_tags or ())
    if "Retracted Publication" in pt:
        return {"g": "Retracted publication", "l": ["Retracted. Do not rely on its findings."]}
    if "Retraction of Publication" in pt:
        return {"g": "Retraction notice", "l": []}
    if "Preprint" in pt:
        return {"g": "Preprint", "l": ["Not yet peer reviewed."]}
    if pt & {"Systematic Review", "Meta-Analysis"}:
        return {"g": "Systematic review or meta-analysis", "l": ["Only as reliable as the studies it combines."]}
    if pt & {"Practice Guideline", "Guideline", "Consensus Development Conference"}:
        return {"g": "Guideline or consensus statement", "l": []}
    if pt & {"Randomized Controlled Trial", "Clinical Trial, Phase III", "Clinical Trial, Phase IV"}:
        return {"g": "Randomized or phase 3 trial", "l": []}
    if pt & {"Clinical Trial, Phase I", "Clinical Trial, Phase II", "Clinical Trial", "Controlled Clinical Trial"}:
        return {"g": "Early-phase or non-randomized trial", "l": ["Small or without a randomized comparison."]}
    if ("Animals" in tags and "Humans" not in tags) or (LAB.search(title or "") and "Humans" not in tags):
        return {"g": "Laboratory or animal study", "l": ["Results may not apply to people."]}
    if "Case Reports" in pt:
        return {"g": "Case report", "l": ["Describes one or a few patients."]}
    if pt & {"Observational Study", "Multicenter Study"} or mesh & OBS_MESH:
        return {"g": "Observational study", "l": ["Shows associations, not cause and effect."]}
    if pt & {"Review", "Scoping Review"}:
        return {"g": "Narrative review", "l": ["Summarizes other work; not a systematic search."]}
    if pt & {"Editorial", "Comment", "Letter", "News"}:
        return {"g": "Commentary or letter", "l": ["Opinion or brief report."]}
    return {"g": "Research article", "l": ["Study type not yet indexed by PubMed."]}
