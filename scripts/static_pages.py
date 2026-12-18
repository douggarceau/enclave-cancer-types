"""Build diagnosis permalinks and a content-dated sitemap from Enclave's template.

Run after feed updates and before validation. Run with --migrate-links once when
upgrading legacy pages. The shared styles and scripts are taken from type.html.
"""
import argparse
from datetime import date, datetime, timezone
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://enclavecancer.com/"
BANNER = BASE + "img/banner-types.jpg"
CHANGELOG = "scripts/lastmod.json"
META = re.compile(r"<!-- diagnosis-metadata -->.*?<!-- /diagnosis-metadata -->", re.S)
STYLE = re.compile(r"<style>(.*?)</style>", re.S)
INLINE = re.compile(r"<script>(.*?)</script>", re.S)
# Only public, indexable sections. Keep the feedback and personal list pages out.
FIXED = {
    "index.html": ["feeds/_top5.json", "data/conferences.json", "data/types.json", "feeds/_grants.json"],
    "centers.html": ["data/directory.json"],
    "clinicians.html": ["feeds/_clinicians.json", "data/directory.json"],
    "conferences.html": ["data/conferences.json"],
    "drugs.html": [],
    "experts.html": ["feeds/experts/*.json"],
    "fda.html": ["feeds/_fda.json"],
    "finder.html": ["data/types.json"],
    "funded.html": ["feeds/funded/*.json"],
    "grants.html": ["feeds/_grants.json"],
    "news.html": ["feeds/_pediatric.json"],
    "patients.html": ["data/types.json", "feeds/_patient_index.json", "feeds/_questions.json"],
    "privacy.html": [],
    "corrections.html": ["data/corrections.json"],
    "original/index.html": ["feeds/original/latest.json"],
}

def filename(slug):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("Invalid diagnosis identifier")
    return "diagnosis-" + slug + ".html"

def read(path):
    return path.read_text(encoding="utf-8")

def load(path):
    return json.loads(read(path))

def write(path, body):
    if not path.exists() or read(path) != body:
        path.write_text(body, encoding="utf-8")

def one(text, old, replacement):
    if text.count(old) != 1:
        raise ValueError("Diagnosis template changed at " + old[:60])
    return text.replace(old, replacement)

def migrate(root=ROOT):
    """Idempotent migration of directory links, printable URLs and Top 5 links."""
    for page in root.glob("*.html"):
        if page.name.startswith("diagnosis-"):
            continue
        text = read(page)
        text = re.sub(r"type\.html\?t=([a-z0-9-]+)", lambda x:filename(x[1]), text)
        text = text.replace("type.html?t='+encodeURIComponent(x.type.k)+'", "diagnosis-'+encodeURIComponent(x.type.k)+'.html")
        text = text.replace("type.html?t='+t.k+'", "diagnosis-'+encodeURIComponent(t.k)+'.html")
        if "type.html?t=" in text:
            raise ValueError("Unexpected legacy URL in " + page.name)
        write(page, text)

def metadata(topic):
    name = topic["n"]
    url = BASE + filename(topic["k"])
    title = name + " | Enclave"
    age = ("adult and pediatric" if "adult" in topic["a"] and "pediatric" in topic["a"]
           else "pediatric" if "pediatric" in topic["a"] else "adult")
    description = f"{name} · Explore {age} patient resources, research papers, clinical trial records and questions for your care team."
    schema = {"@context":"https://schema.org", "@type":"WebPage", "name":title,
              "url":url, "description":description, "inLanguage":"en", "image":BANNER}
    ld = json.dumps(schema, ensure_ascii=False).replace("<", "\\u003c")
    return f"""<title>{escape(title)}</title>
<link rel="canonical" href="{url}">
<meta name="description" content="{escape(description)}">
<meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{escape(description)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Enclave Cancer Resources">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{BANNER}">
<meta property="og:image:alt" content="Two scientists working at laboratory benches">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{escape(title)}">
<meta name="twitter:description" content="{escape(description)}">
<meta name="twitter:image" content="{BANNER}">
<script type="application/ld+json">{ld}</script>"""

def compact(template):
    """Factor out all large styles and the scripts at the end of the body."""
    clean, removed = META.subn("<!-- head-placeholder -->", template)
    if removed != 1:
        raise ValueError("Missing diagnosis metadata markers")
    css = "\n".join(STYLE.findall(clean))
    clean = STYLE.sub("", clean)
    clean = one(clean, "</head>", '<link rel="stylesheet" href="diagnosis-pages.css">\n</head>')
    # Keep the inline contrast preferences and the deferred navigation in place.
    top, sep, bottom = clean.partition("</footer>")
    if not sep or not bottom.strip().endswith("</html>"):
        raise ValueError("Missing footer boundary")
    scripts = INLINE.findall(bottom)
    if not scripts or not any("pageh1" in code for code in scripts):
        raise ValueError("Missing diagnosis app")
    js = "\n;\n".join(scripts)
    bottom = INLINE.sub("", bottom)
    bottom = one(bottom, "</body>", '<script src="diagnosis-pages.js"></script>\n</body>')
    return top + sep + bottom, css, js

def render(shell, topic, summary, guides, items):
    name, slug = topic["n"], topic["k"]
    url = BASE + filename(slug)
    text = one(shell, '<html lang="en">', f'<html lang="en" data-diagnosis="{slug}">')
    text = one(text, "<!-- head-placeholder -->", metadata(topic))
    text = one(text, '<h1 id="pageh1">Cancer type</h1>', '<h1 id="pageh1">'+escape(name)+'</h1>')
    text = one(text, 'id="trialLive" href="finder.html"', f'id="trialLive" href="finder.html?t={slug}"')
    text = one(text, 'href="mailto:?subject=Enclave%3A%20Cancer%20type%20updates"',
               'href="mailto:?subject='+quote(name+" | Enclave",safe="")+'&amp;body='+quote(url,safe="")+'"')
    source = topic["info"]
    text = one(text, 'id="info" href="index.html#types">Cancer type information</a>',
               'id="info" href="'+escape(source["url"])+'">'+escape(source["label"])+'</a>')
    # Useful content, links and the correct diagnosis remain available before JS runs.
    if summary:
        text = one(text, '<div id="psum"><p>Loading the plain-language summary…</p></div>',
                   '<div id="psum"><p>'+escape(summary)+'</p></div>')
    refs = []
    for guide in guides:
        label = "NCI related topic" if guide.get("related") else "NCI patient guide"
        refs.append('<li><a href="'+escape(guide["patient"])+'">'+label+' · '+escape(guide["t"])+'</a></li>')
    refs.append(f'<li><a href="finder.html?t={slug}">Find a clinical trial for {escape(name)}</a></li>')
    text = one(text, 'id="plearn"></ul>', 'id="plearn">'+"".join(refs)+'</ul>')
    # No inferred status or enrollment claims. The live feed adds metadata and controls.
    posts = ['<li><a href="'+escape(it["url"])+'">'+escape(it["title"])+'</a></li>' for it in items[:5]]
    fallback = '<ul class="blist">'+"".join(posts)+'</ul>' if posts else '<p>No matching updates in the latest check.</p>'
    text = one(text, 'id="feed"><p class="empty">Loading updates…</p>', 'id="feed">'+fallback)
    return text

def stable(value):
    """A poll timestamp alone does not mean that public content has changed."""
    if isinstance(value, dict):
        return {k:stable(v) for k,v in value.items() if k not in ("updated","checked","fetched")}
    if isinstance(value, list):
        return [stable(x) for x in value]
    return value

def fingerprint(value):
    data = json.dumps(stable(value), sort_keys=True, separators=(",",":"), ensure_ascii=False)
    return sha256(data.encode("utf-8")).hexdigest()

def entry(previous, digest, today):
    if previous and previous["hash"] == digest and date.fromisoformat(previous["date"]) <= date.fromisoformat(today):
        return previous
    return {"hash":digest, "date":today}

def build(root=ROOT, today=None):
    root = Path(root)
    today = today or datetime.now(timezone.utc).date().isoformat()
    state = root / CHANGELOG
    old = load(state) if state.exists() else {}
    records = {}
    topics = load(root/"data/types.json")
    pdq = load(root/"feeds/_pdq.json")["types"]
    seer = load(root/"feeds/_seer.json")["types"]
    fda = load(root/"feeds/_fda.json")["items"]
    summaries = load(root/"feeds/_patient_index.json")["items"]
    question_hash = fingerprint(load(root/"feeds/_questions.json"))
    tmpl = read(root/"type.html")
    shell, css, js = compact(tmpl)
    write(root/"diagnosis-pages.css", css)
    write(root/"diagnosis-pages.js", js)
    for page, paths in FIXED.items():
        data = [read(root/page)]
        for pattern in paths:
            files = sorted(root.glob(pattern))
            if not files:
                raise ValueError("Missing sitemap source " + pattern)
            data.extend(load(path) for path in files)
        records[page] = entry(old.get(page), fingerprint(data), today)
    for t in topics:
        k = t["k"]
        page = filename(k)
        if page in records:
            raise ValueError("Duplicate diagnosis page " + k)
        items = load(root/f"feeds/{k}.json")["items"]
        guides = pdq.get(k, [])
        text = render(shell, t, summaries.get(k,""), guides, items)
        write(root/page, text)
        content = [text, items, guides, seer.get(k), [i for i in fda if k in i.get("topics", [])],
                   question_hash, *(load(root/f"feeds/{kind}/{k}.json") for kind in ("patient","experts","funded"))]
        records[page] = entry(old.get(page), fingerprint(content), today)
    urls = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for name, data in records.items():
        url = BASE if name == "index.html" else BASE + (name[:-len("index.html")] if name.endswith("/index.html") else name)
        urls.append(f'<url><loc>{url}</loc><lastmod>{data["date"]}</lastmod></url>')
    write(root/"sitemap.xml", "\n".join(urls) + "\n</urlset>\n")
    write(state, json.dumps(records, sort_keys=True, indent=1)+"\n")
    return len(topics)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--migrate-links",action="store_true")
    if parser.parse_args().migrate_links:
        migrate()
    print("Diagnosis pages:",build())
