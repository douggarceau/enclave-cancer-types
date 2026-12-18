"""Registry-backed classification of research records for Enclave's diagnoses.

One decision function serves papers, clinical trials, the pediatric news feed, the
Expert Finder and the FDA notices. Each decision is traceable: it names the rule,
the registry version and the evidence (where the diagnosis was recognized).

Decisions
  accept      specific evidence for the diagnosis, no conflicting subtype, ages consistent
  reject      no evidence, an excluded subtype only, or the wrong population
  quarantine  ambiguous: mentioned only in an exclusion, or a conflicting subtype leads
              the record. Quarantined records are withheld from the site and listed in
              feeds/_quarantine.json for review.

Recognition is contextual: "small cell" inside "non-small cell", "Hodgkin" inside
"non-Hodgkin", and mentions after "excluding", "except", "other than", "without" or
"not" do not count as evidence.
"""
import json, os, re, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRY = os.path.join(ROOT, "data", "registry", "diseases.json")
SEEDS = os.path.join(ROOT, "data", "registry", "seeds.json")

CHILD_TAGS = {"Child", "Child, Preschool", "Infant", "Infant, Newborn", "Adolescent"}
ADULT_TAGS = {"Adult", "Aged", "Aged, 80 and over", "Middle Aged"}
NEGATORS = r"(?:excluding|exclusion of|except(?: for)?|other than|apart from|(?<!with or )without|not including|rather than|no evidence of|free of|ruled out)"
SURVIVORSHIP = re.compile(r"\b(?:childhood|pediatric|paediatric|adolescent)\b.{0,80}\b(?:survivors?|late effects?|long[- ]term follow)"
                          r"|\b(?:survivors?|late effects?)\b.{0,40}\b(?:childhood|pediatric|paediatric|adolescent)\b", re.I)
SPELL = (("leukaemia", "leukemia"), ("tumour", "tumor"), ("oesophag", "esophag"), ("haem", "hem"),
         ("paediatric", "pediatric"), ("anaemia", "anemia"), ("’", "'"), ("ö", "o"))


def fold(text):
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    for a, b in SPELL:
        text = text.replace(a, b)
    text = re.sub(r"[‐-―−]", "-", text)
    text = re.sub(r"'s\b", "", text)
    return re.sub(r"\s+", " ", text)


def _term_pattern(term):
    """Singular and plural forms: "germ cell tumors" also matches "germ cell tumor"."""
    base = fold(term).strip()
    if len(base) > 4 and base.endswith("s") and not base.endswith(("ss", "us", "is")):
        base = base[:-1]
    t = re.escape(base)
    t = t.replace(r"\-", r"[- ]?").replace(r"\ ", r"[- ]")
    return t + r"(?:s|es)?"


class Registry:
    def __init__(self, path=REGISTRY):
        doc = None
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
        if doc is None:
            with open(SEEDS, encoding="utf-8") as f:
                seeds = json.load(f)
            doc = {"version": "seeds-" + seeds["version"], "groups": seeds["groups"],
                   "diagnoses": [dict(d, codes={}, verifiedSynonyms=[], status="seed") for d in seeds["diagnoses"]]}
        self.doc = doc
        self.version = doc.get("version", "unknown")
        self.by_key = {d["key"]: d for d in doc["diagnoses"]}
        self.children = {}
        for d in doc["diagnoses"]:
            for parent in d.get("narrowerThan", []):
                self.children.setdefault(parent, []).append(d["key"])
        self._compiled = {}

    def terms(self, key):
        d = self.by_key[key]
        names = list(d.get("synonyms", [])) + list(d.get("verifiedSynonyms", []))
        # Never borrow a name that also identifies an exclusive sibling.
        sibling = {fold(s) for k in d.get("exclusiveWith", []) for s in self.by_key[k].get("synonyms", [])}
        names = [n for n in names if fold(n) not in sibling and len(fold(n)) >= 4]
        return list(dict.fromkeys(names))

    def matcher(self, key):
        if key not in self._compiled:
            d = self.by_key[key]
            terms = sorted(self.terms(key), key=len, reverse=True)
            words = re.compile(r"(?<![a-z0-9])(?:" + "|".join(_term_pattern(t) for t in terms) + r")(?![a-z0-9])") if terms else None
            abbr = [a for a in d.get("abbreviations", []) if a.upper() == a and len(a) >= 3 and a not in ("ALL",)]
            abbr_re = re.compile(r"(?<![A-Za-z0-9-])(?:" + "|".join(re.escape(a) for a in abbr) + r")(?![A-Za-z0-9])") if abbr else None
            self._compiled[key] = (words, abbr_re)
        return self._compiled[key]

    def mesh_labels(self, key):
        """MeSH headings that identify this diagnosis in PubMed or registry indexing.

        Verified descriptors marked as identifying the diagnosis, plus curated headings
        used by no other diagnosis except its own adult or childhood counterpart. A heading
        shared with a subtype or a sibling is too broad to identify this diagnosis."""
        d = self.by_key[key]
        labels = {m["label"] for m in d.get("codes", {}).get("mesh", []) if m.get("identifiesSubtype")}
        if not hasattr(self, "_mesh_owners"):
            self._mesh_owners = {}
            for e in self.doc["diagnoses"]:
                for name in e.get("meshNames", []):
                    self._mesh_owners.setdefault(name, set()).add(e["key"])
        variants = {key} | set(d.get("populationVariantOf", []))
        for name in d.get("meshNames", []):
            if self._mesh_owners.get(name, set()) <= variants and d.get("specificity") != "state":
                labels.add(name)
        return labels


def find(reg, key, text, folded=None):
    """Mentions of a diagnosis in text, each flagged when its context discounts it."""
    if not text:
        return []
    words, abbr = reg.matcher(key)
    f = folded if folded is not None else fold(text)
    hits = []
    if words:
        for m in words.finditer(f):
            before = f[max(0, m.start() - 40):m.start()]
            bad = None
            if re.search(r"(?:^|[^a-z])non[- ]?$", before):
                bad = "prefixed by non-"
            elif re.search(r"\b" + NEGATORS + r"\b[ ,]+(?:[\w/-]+[ ,]+)?$", before):
                bad = "negated or excluded"
            hits.append({"text": m.group(0), "at": m.start(), "discounted": bad})
    letters = re.sub(r"[^A-Za-z]", "", text)
    shouting = letters and sum(c.isupper() for c in letters) > 0.6 * len(letters)
    if abbr and not shouting:
        for m in abbr.finditer(text):
            before = text[max(0, m.start() - 6):m.start()].lower()
            hits.append({"text": m.group(0), "at": m.start(), "discounted": "prefixed by non-" if before.endswith(("non-", "non ")) else None})
    return hits


def evidence(reg, key, fields):
    """fields: list of (name, text). Narrower diagnoses count as evidence for broader ones."""
    found = {"strong": [], "weak": [], "discounted": []}
    keys = [key] + reg.children.get(key, [])
    for name, text in fields:
        if not text:
            continue
        folded = fold(text)
        for k in keys:
            for h in find(reg, k, text, folded):
                bucket = "discounted" if h["discounted"] else ("strong" if name in ("title", "condition", "keyword") else "weak")
                found[bucket].append(f"{name}:{h['text'].strip()}" + (f" ({h['discounted']})" if h["discounted"] else ""))
    return found


def age_conflict(reg, key, tags, text=""):
    """Pediatric diagnoses need child subjects; adult diagnoses need adult subjects (MeSH check tags).
    Studies of adults treated for a childhood cancer (survivorship, late effects) stay eligible."""
    pop = reg.by_key[key]["population"]
    tags = set(tags or ())
    if pop == "pediatric" and SURVIVORSHIP.search(text or ""):
        return None
    if not tags & (CHILD_TAGS | ADULT_TAGS):
        return None
    if pop == "pediatric" and not tags & CHILD_TAGS:
        return "indexed for adults only"
    if pop == "adult" and not tags & ADULT_TAGS and tags & CHILD_TAGS - {"Adolescent"}:
        return "indexed for children only"
    return None


def classify(reg, key, record):
    """record: {"title", "abstract", "keywords": [], "mesh": [labels], "checkTags": [], "conditions": [], "signals": bool}

    "signals" is False when the source's indexing (abstract, MeSH, conditions) could not be
    fetched; the decision then rests on the title and is marked provisional.
    """
    d = reg.by_key[key]
    fields = [("title", record.get("title"))]
    fields += [("condition", c) for c in record.get("conditions") or []]
    fields += [("keyword", k) for k in record.get("keywords") or []]
    fields.append(("abstract", record.get("abstract")))
    ev = evidence(reg, key, fields)
    mesh_hits = sorted(set(record.get("mesh") or []) & reg.mesh_labels(key))
    for k in reg.children.get(key, []):
        mesh_hits += sorted(set(record.get("mesh") or []) & reg.mesh_labels(k))
    strong = ev["strong"] + [f"mesh:{m}" for m in mesh_hits] + list(record.get("extraEvidence") or [])
    base = {"v": reg.version, "dx": key}
    ncit = d.get("codes", {}).get("ncit")
    if ncit:
        base["ncit"] = ncit["code"]

    # Subtype protection: an exclusive sibling named in the title while this
    # diagnosis is named only in the abstract.
    sib_title = []
    for s in d.get("exclusiveWith", []):
        if [h for h in find(reg, s, record.get("title") or "") if not h["discounted"]]:
            sib_title.append(s)
    own_title = [e for e in ev["strong"] if e.startswith("title:")]

    age = age_conflict(reg, key, record.get("checkTags"), (record.get("title") or "") + " " + (record.get("abstract") or ""))
    if age:
        return dict(base, decision="reject", rule="population", why=age)
    if sib_title and not own_title:
        if strong or ev["weak"]:
            return dict(base, decision="quarantine", rule="subtype-conflict",
                        why="title names " + ", ".join(sib_title) + "; this diagnosis appears only elsewhere",
                        evidence=(strong + ev["weak"])[:4])
        return dict(base, decision="reject", rule="subtype-protection", why="title names " + ", ".join(sib_title))
    if strong:
        return dict(base, decision="accept", rule="specific-mention", evidence=strong[:4])
    if ev["weak"]:
        return dict(base, decision="accept", rule="abstract-mention", evidence=ev["weak"][:4])
    if ev["discounted"]:
        return dict(base, decision="quarantine", rule="context", why="mentioned only in a negated or excluded context",
                    evidence=ev["discounted"][:4])
    if not record.get("signals"):
        return dict(base, decision="accept", rule="query-match-provisional",
                    why="source indexing unavailable; matched by the source query only")
    return dict(base, decision="reject", rule="no-evidence", why="not named in the title, abstract, keywords, conditions or MeSH terms")


_REG = None


def registry():
    global _REG
    if _REG is None:
        _REG = Registry()
    return _REG


def reset():
    global _REG
    _REG = None
