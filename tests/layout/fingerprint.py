"""Static layout fingerprint for the Enclave layout lock.

Records, for every locked page, a hash of the page chrome (alert bar, utility bar,
masthead, main menu, tool row, homepage photograph, footer bands), a hash of all
styling, and the order of the top-level sections. Page content that the daily
update rewrites (feeds, lists, dates) is not fingerprinted, so research updates
never trip the lock. Standard library only.
"""
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[2]
BASELINE = Path(__file__).with_name("baseline.json")

# Version 1 (current Enclave). Diagnosis pages are generated from type.html, so two
# representative ones are enough to catch template drift.
LOCKED_V1 = ["index.html", "type.html", "centers.html", "clinicians.html", "conferences.html",
             "drugs.html", "experts.html", "fda.html", "feedback.html", "finder.html",
             "funded.html", "grants.html", "mylist.html", "news.html", "patients.html",
             "privacy.html", "corrections.html",
             "diagnosis-small-cell-lung-cancer.html", "diagnosis-childhood-medulloblastoma.html"]
# Version 2 (Original Enclave).
LOCKED_V2 = ["original/index.html"]
LOCKED = LOCKED_V1 + LOCKED_V2

# Chrome regions, matched on the first element carrying the class or id.
REGIONS = [("alert", "class", "alert"), ("util", "class", "util"), ("masthead", "class", "mid"),
           ("menu", "class", "menu"), ("tools", "class", "crumb"), ("hero", "class", "hero"),
           ("cta", "class", "cta"), ("qbar", "class", "qbar"), ("footer", "class", "foot"),
           ("base", "class", "base"),
           # Original Enclave chrome
           ("o-masthead", "class", "enclave-box"), ("o-bar", "class", "fbbar"),
           ("o-ticker", "class", "ticker"), ("o-footer", "class", "fband")]
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
DYNAMIC_ATTRS = re.compile(r'\s(?:data-updated|data-count|aria-expanded|aria-pressed)="[^"]*"')
SKIP_BLOCKS = re.compile(r"<!-- diagnosis-metadata -->.*?<!-- /diagnosis-metadata -->", re.S)


class _Tree(HTMLParser):
    """Records element spans so regions can be cut out of the source."""

    def __init__(self, text):
        super().__init__(convert_charrefs=False)
        self.text = text
        self.lines = [0]
        for line in text.splitlines(keepends=True):
            self.lines.append(self.lines[-1] + len(line))
        self.stack, self.spans = [], []
        self.feed(text)

    def _pos(self):
        line, col = self.getpos()
        return self.lines[line - 1] + col

    def handle_starttag(self, tag, attrs):
        start = self._pos()
        node = {"tag": tag, "attrs": dict(attrs), "start": start, "end": None,
                "depth": len(self.stack)}
        self.spans.append(node)
        if tag not in VOID:
            self.stack.append(node)
        else:
            node["end"] = start + len(self.get_starttag_text() or "")

    def handle_startendtag(self, tag, attrs):
        start = self._pos()
        self.spans.append({"tag": tag, "attrs": dict(attrs), "start": start,
                           "end": start + len(self.get_starttag_text() or ""), "depth": len(self.stack)})

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]["tag"] == tag:
                node = self.stack[i]
                node["end"] = self.text.find(">", self._pos()) + 1
                del self.stack[i:]
                return


def _norm(fragment):
    fragment = SKIP_BLOCKS.sub("", fragment)
    fragment = DYNAMIC_ATTRS.sub("", fragment)
    return re.sub(r"\s+", " ", fragment).strip()


def _digest(text):
    return sha256(text.encode("utf-8")).hexdigest()[:16]


def _styles(page_path, text):
    parts = re.findall(r"<style[^>]*>(.*?)</style>", text, re.S)
    for href in re.findall(r'<link[^>]+rel="stylesheet"[^>]+href="([^"]+)"', text) + \
            re.findall(r'<link[^>]+href="([^"]+)"[^>]+rel="stylesheet"', text):
        if href.startswith(("http:", "https:", "//")):
            parts.append("external:" + href)
            continue
        local = (page_path.parent / href.split("?")[0]).resolve()
        if local.is_file():
            parts.append(local.read_text(encoding="utf-8"))
    return _digest(_norm("\n".join(parts)))


def page_fingerprint(rel):
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    tree = _Tree(text)
    regions, order = {}, []
    for name, kind, value in REGIONS:
        for node in tree.spans:
            attr = node["attrs"].get(kind) or ""
            if (kind == "class" and value in attr.split()) or (kind == "id" and attr == value):
                if node["end"]:
                    regions[name] = _digest(_norm(text[node["start"]:node["end"]]))
                    order.append((node["start"], name))
                break
    main = next((n for n in tree.spans if n["tag"] == "main"), None)
    skeleton = []
    if main:
        for node in tree.spans:
            if node["depth"] == main["depth"] + 1 and main["start"] < node["start"] < (main["end"] or 0) \
                    and node["tag"] not in ("script", "style", "link"):
                skeleton.append(node["tag"] + "." + ".".join(sorted((node["attrs"].get("class") or "").split()))
                                + ("#" + node["attrs"]["id"] if node["attrs"].get("id") else ""))
    headings = [re.sub(r"<[^>]+>|\s+", " ", h).strip()
                for h in re.findall(r"<h[12][^>]*>(.*?)</h[12]>", SKIP_BLOCKS.sub("", text), re.S)]
    return {"styles": _styles(path, text), "regions": regions,
            "regionOrder": [name for _, name in sorted(order)],
            "mainSkeleton": _digest("|".join(skeleton)), "staticHeadings": _digest("|".join(headings))}


def fingerprint(pages=None):
    out = {}
    for rel in pages or LOCKED:
        if (ROOT / rel).is_file():
            out[rel] = page_fingerprint(rel)
    return out


def compare(baseline, current):
    """List every locked element that changed, so the report names what moved."""
    problems = []
    for rel, expected in baseline.items():
        got = current.get(rel)
        if got is None:
            problems.append(f"{rel}: locked page is missing")
            continue
        for key in ("styles", "mainSkeleton", "staticHeadings"):
            if got[key] != expected[key]:
                problems.append(f"{rel}: {key} changed")
        if got["regionOrder"] != expected["regionOrder"]:
            problems.append(f"{rel}: section order changed {expected['regionOrder']} -> {got['regionOrder']}")
        for name, digest in expected["regions"].items():
            if got["regions"].get(name) != digest:
                problems.append(f"{rel}: {name} changed")
    return problems


if __name__ == "__main__":
    print(json.dumps(fingerprint(), indent=1))
