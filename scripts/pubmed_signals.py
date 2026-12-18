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
    notices = []
    for cc in art.findall("MedlineCitation/CommentsCorrectionsList/CommentsCorrections"):
        kind = cc.get("RefType") or ""
        if kind in NOTICE:
            ref = (cc.findtext("PMID") or "").strip()
            notices.append({"t": NOTICE[kind], "pmid": ref if re.fullmatch(r"\d{1,9}", ref) else ""})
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
