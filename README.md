# Enclave Cancer Resources

An A to Z directory of 151 adult and pediatric cancers and blood disorders. Each cancer type has its own page of research papers (PubMed) and clinical trial updates (ClinicalTrials.gov), refreshed once a day.

Read `CLAUDE.md` before changing anything: the layout is locked.

## Two versions

- `/` — current Enclave (Version 1, default).
- `/original/` — Original Enclave (Version 2), recovered from douggarceau/irtc-site commit 7982661 on a white page.

Both read the same verified feeds. Each links to the other.

## Files

- `index.html` front page and A to Z directory; `type.html` template for the 151 `diagnosis-*.html` pages
- `data/types.json` cancer types and search terms; `data/registry/seeds.json` curated registry inputs
- `data/registry/diseases.json` versioned disease registry with verified NCIt, ICD-O-3, ICD-10-CM and MeSH identifiers (built by `scripts/registry.py`)
- `feeds/` one file per cancer type, plus `_quarantine.json` (withheld records), `_classification.json` (every decision by rule), `_freshness.json` and `original/` (Version 2 data)
- `scripts/update_feeds.py` the daily update; `scripts/classify.py` registry classification; `scripts/controls.py`, `scripts/safety_checks.py`, `scripts/validate_site.py` checks run before anything publishes
- `docs/CONTROLS.md` and `data/controls.json` the 24 safety controls and their tested status
- `tests/layout/` the layout lock (static and rendered, desktop and mobile)

## Workflows

- **Update cancer type feeds** — daily at 10:17 UTC. Publishes only if the whole tree validates.
- **Site checks** — offline tests on every push.
- **Layout lock** — on every push and daily.

Information only. Not medical advice.
