# Enclave safety controls

Status as of 2026-12-18. Source of truth: `data/controls.json`. A control is called operational only after it has passed its tests and run in production.

## Classification controls

### 1. Canonical disease identifiers
- **Status:** tested offline; first production run pending
- **How:** scripts/registry.py builds data/registry/diseases.json: NCIt concept per diagnosis from the NCI EVS API, versioned; every published record carries the registry version and NCIt code (cls).
- **Tests:** scripts/test_controls.py RegistryBuild
- **Limits:** Codes exist only after the first live registry build. Unresolved diagnoses stay quarantined with no codes.

### 2. Cross-validation between terminology systems
- **Status:** tested offline; first production run pending
- **How:** Registry build rejects retired concepts, adult/childhood population mismatches, a concept shared with an exclusive sibling, and ICD-O-3 morphology outside the expected family; records MeSH-NCIt shared terms; confirms each ICD-10-CM code in the current table.
- **Tests:** test_controls.RegistryBuild
- **Limits:** Morphology families are checked for 55 histology-defined diagnoses.

### 3. Cancer subtype protection
- **Status:** tested offline; first production run pending
- **How:** classify.py: exclusive siblings (e.g. small cell vs non-small cell lung cancer, Hodgkin vs non-Hodgkin); broader terms, site-only codes and shared MeSH headings never identify a subtype; FDA notices gated too.
- **Tests:** test_classification.Subtypes

### 4. Adult and pediatric age validation
- **Status:** operational (registry ages); MeSH check-tag rule tested offline
- **How:** Existing registry age-group and age-limit rules for trials and papers; added PubMed MeSH check tags (Child, Adult, ...) with an exception for childhood-cancer survivorship.
- **Tests:** test_feed_relevance, test_classification.Ages

### 5. Contextual disease recognition
- **Status:** tested offline; first production run pending
- **How:** Mentions after 'non-', 'excluding', 'except', 'other than', 'without' (not 'with or without') and similar do not count; all-caps titles do not match abbreviations.
- **Tests:** test_classification.Context
- **Limits:** Rule-based, English only.

### 6. Quarantine of ambiguous records
- **Status:** tested offline; first production run pending
- **How:** Records mentioned only in an exclusion, or led by a conflicting subtype, or containing outside-text instructions, are withheld and listed in feeds/_quarantine.json.
- **Tests:** Integration run on the full feed tree

### 7. Continuous revalidation
- **Status:** tested offline; first production run pending
- **How:** Every daily run re-screens all retained and fresh records (including feeds whose source failed) against the current registry; feeds record the registry version used.
- **Tests:** safety_checks.run

### 8. Traceable classification decisions
- **Status:** tested offline; first production run pending
- **How:** Each record's cls names registry version, rule and evidence (title, abstract, keyword, condition or MeSH); feeds/_classification.json logs every decision by rule.
- **Tests:** test_classification.Traceability

## Scientific reliability controls

### 9. Retraction and correction detection
- **Status:** operational (PubMed publication types); linked-notice detection tested offline
- **How:** Publication types (Retracted Publication, Expression of Concern, Published Erratum) plus PubMed CommentsCorrections links (retraction, correction, expression of concern, update). Retracted papers are labeled and excluded from Top 5 and Expert Finder counts.
- **Tests:** test_controls.Signals

### 10. Evidence grading
- **Status:** tested offline; first production run pending
- **How:** pubmed_signals.grade: study type from PubMed publication types and MeSH (systematic review, randomized/phase 3, early-phase, observational, case report, laboratory or animal, review, commentary, preprint) with its main limitation, shown as a tag.
- **Tests:** test_controls.Signals.test_grades
- **Limits:** Grades describe study design only, not individual study quality.

### 11. Clinical trial recruitment and lifecycle verification
- **Status:** tested offline; first production run pending
- **How:** Status must be a registry status; closed studies cannot be labeled recruiting; recruiting studies not updated in over two years are labeled as such. Only this run's registry records are published.
- **Tests:** test_controls.Lifecycle

### 12. Source and publication identifier authentication
- **Status:** tested offline; first production run pending
- **How:** PMID, NCT, DOI and PMC formats; each link must equal the identifier's official record address; PubMed replies are matched to the requested PMID.
- **Tests:** test_controls.Identifiers

### 13. Independent verification of AI-generated claims
- **Status:** built and tested; nothing to verify yet
- **How:** Any record marked generatedBy must carry a passed verification against its source text: every number and most content words must appear in the source. The validator blocks publication otherwise.
- **Tests:** test_controls.Claims
- **Limits:** Enclave currently publishes no AI-generated text.

### 14. Numerical, statistical and population validation
- **Status:** operational (SEER checks); record checks tested offline
- **How:** Dates, publication years and trial age limits checked on every record; existing SEER percentage, period and cohort-population checks.
- **Tests:** test_controls.Numbers, test_seer

### 15. Conflicting-evidence identification
- **Status:** partial
- **How:** Formally linked notices are detected and shown: expressions of concern, retractions, corrections, updated versions and published comments.
- **Tests:** test_controls.Signals
- **Limits:** Contradictory findings between independent studies are not detected.

### 16. Automatic publication circuit breaker
- **Status:** operational (whole-tree validation); outage breaker tested offline
- **How:** Nothing publishes unless the full candidate tree validates. The run also stops, keeping the last verified version, when more than 20% of diagnosis refreshes fail or sources return under 30% of the previous run's records. The registry keeps its last verified build on any service failure.
- **Tests:** test_controls.Breaker

## Clinical, privacy and operational controls

### 17. Privacy by design
- **Status:** operational
- **How:** No accounts, no patient records; preferences stay in the browser; the validator rejects any form field asking for diagnosis, birth date, insurance or record numbers.
- **Tests:** test_privacy.cjs, safety_checks
- **Limits:** The homepage view counter (hits.sh) is disclosed on the privacy page.

### 18. Protection against prompt injection from external material
- **Status:** tested offline; first production run pending
- **How:** Titles, abstracts and registry conditions are scanned for instructions aimed at an AI or a browser; matches are quarantined; all page rendering escapes source text. CLAUDE.md states that outside text is data.
- **Tests:** test_controls.Injection
- **Limits:** No language model processes outside text in the update today.

### 19. Least-privilege permissions and secure deployment credentials
- **Status:** tested
- **How:** Workflows default to no permissions; only the feed job may write repository contents; checks run read-only; actions pinned to versions; repository scanned for keys and tokens.
- **Tests:** test_security

### 20. Qualified medical review for high-risk clinical claims
- **Status:** not operational: no reviewer assigned
- **How:** Dosing, treatment-recommendation and survival statements may appear only as attributed excerpts from official sources (NCI, MedlinePlus, SEER, FDA) or with a recorded review by a qualified clinician; anything else is blocked.
- **Tests:** test_controls.Claims, safety_checks
- **Limits:** Enclave has no qualified medical reviewer. The gate blocks such claims; it cannot review them.

### 21. Source freshness and staleness monitoring
- **Status:** tested offline; first production run pending
- **How:** feeds/_freshness.json lists every source's age against its limit; stale sources are reported in the run status and as warnings.
- **Tests:** safety_checks.freshness

### 22. Separation of research information and personal medical advice
- **Status:** tested offline; first production run pending
- **How:** Every page must show the information-only notice; Enclave's own text is scanned for personal-advice wording.
- **Tests:** safety_checks.run

### 23. Translation accuracy validation
- **Status:** not operational
- **How:** Machine translation is labeled on every page as not checked by a medical professional, with a one-tap return to English; identifiers are marked not to translate in Version 2.
- **Tests:** safety_checks.run
- **Limits:** Translated text is not checked for accuracy.

### 24. Public correction reporting and accountability
- **Status:** tested offline; first production run pending
- **How:** corrections.html: how listings are checked and withdrawn, the corrections log (data/corrections.json), the latest daily check counts, and Contact the Publisher for errors.
- **Tests:** Layout lock and page checks
