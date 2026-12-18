"""Sitemap and public pages of the research site."""
import json, os, re, sys, tempfile, unittest
from pathlib import Path
from xml.etree import ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import static_pages as pages  # noqa: E402


class StaticPages(unittest.TestCase):
    def test_sitemap_lists_public_pages(self):
        locs = [el.findtext("{*}loc") for el in ET.parse(pages.ROOT / "sitemap.xml").getroot()]
        self.assertEqual(set(locs), {pages.BASE, pages.BASE + "corrections.html", pages.BASE + "privacy.html"})

    def test_lastmod_changes_only_with_content(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for page in pages.PAGES:
                (root / page).write_text("<p>" + page + "</p>", encoding="utf-8")
                for src in pages.PAGES[page]:
                    (root / src).parent.mkdir(parents=True, exist_ok=True)
                    (root / src).write_text(json.dumps({"updated": "x", "items": [1]}), encoding="utf-8")
            (root / "scripts").mkdir(exist_ok=True)
            pages.build(root, "2026-12-01")
            (root / "data/corrections.json").write_text(json.dumps({"updated": "y", "items": [1]}), encoding="utf-8")
            pages.build(root, "2026-12-02")
            state = json.loads((root / pages.CHANGELOG).read_text(encoding="utf-8"))
            self.assertEqual(state["corrections.html"]["date"], "2026-12-01", "a new refresh time alone is not a change")
            (root / "data/corrections.json").write_text(json.dumps({"items": [1, 2]}), encoding="utf-8")
            pages.build(root, "2026-12-03")
            state = json.loads((root / pages.CHANGELOG).read_text(encoding="utf-8"))
            self.assertEqual(state["corrections.html"]["date"], "2026-12-03")

    def test_no_patient_pages_or_old_layout_assets(self):
        names = {p.name for p in pages.ROOT.glob("*")}
        self.assertFalse({"type.html", "patients.html", "drugs.html", "finder.html", "navigation.js"} & names)
        self.assertFalse(list(pages.ROOT.glob("diagnosis-*.html")))

    def test_public_pages_link_only_existing_local_files(self):
        for page in ["index.html", "corrections.html", "privacy.html", "404.html"]:
            html = (pages.ROOT / page).read_text(encoding="utf-8")
            for href in re.findall(r'(?:href|src)="([^"#?:]+)', html):
                if href.startswith(("http", "mailto")) or href in ("./", "/"):
                    continue
                self.assertTrue((pages.ROOT / href.lstrip("/")).exists(), page + " links to missing " + href)


if __name__ == "__main__":
    unittest.main()
