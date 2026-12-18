"""Sitemap for the public research pages, with a content-dated lastmod.

The research site has three public pages. Each page's lastmod changes only when the
page or the data it shows changes. The patient-facing version that generated one page
per diagnosis is archived on the GitHub branch archive/current-enclave.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://enclavecancer.com/"
CHANGELOG = "scripts/lastmod.json"
PAGES = {
    "index.html": ["feeds/original/latest.json", "feeds/original/topics.json", "feeds/original/sites.json", "data/conferences.json",
                   "feeds/original/resources.json"],
    "corrections.html": ["data/corrections.json"],
    "privacy.html": [],
}


def read(path):
    return path.read_text(encoding="utf-8")


def load(path):
    return json.loads(read(path))


def fingerprint(parts):
    return sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def build(root=ROOT, today=None):
    root = Path(root)
    today = today or datetime.now(timezone.utc).date().isoformat()
    state = root / CHANGELOG
    old = load(state) if state.exists() else {}
    records = {}
    for page, sources in PAGES.items():
        parts = [read(root / page)]
        for src in sources:
            data = load(root / src)
            if isinstance(data, dict):  # dates of the refresh alone do not count as a change
                data = {k: v for k, v in data.items() if k not in ("updated", "sources")}
            parts.append(data)
        digest = fingerprint(parts)
        prior = old.get(page) or {}
        records[page] = {"hash": digest, "date": prior.get("date", today) if prior.get("hash") == digest else today}
    urls = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for name, data in records.items():
        url = BASE if name == "index.html" else BASE + name
        urls.append(f'<url><loc>{url}</loc><lastmod>{data["date"]}</lastmod></url>')
    (root / "sitemap.xml").write_text("\n".join(urls) + "\n</urlset>\n", encoding="utf-8")
    state.write_text(json.dumps(records, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    return len(records)
