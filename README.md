# Enclave Cancer Resources

An A to Z directory of 151 adult and pediatric cancers and blood disorders. Each cancer type has its own page of research papers (PubMed) and clinical trial updates (ClinicalTrials.gov), refreshed once a day.

- `index.html` front page and A to Z directory
- `type.html?t=<type>` the page for one cancer type
- `data/types.json` the cancer types and the search terms used for each
- `feeds/` one file per cancer type, written by the daily update
- `scripts/update_feeds.py` the daily update (Python standard library only)
- `.github/workflows/update-feeds.yml` runs the update every day at 10:17 UTC

Information only. Not medical advice.
