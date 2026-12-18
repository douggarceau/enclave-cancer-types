"""The stored and refreshed Key Numbers must use the reviewed population."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import update_feeds as feeds

ALL = "acute-lymphoblastic-leukemia-all"
ATRT = "childhood-atypical-teratoid-rhabdoid-tumor-atrt"
SCLC = "small-cell-lung-cancer"
NSCLC = "non-small-cell-lung-cancer"


class SeerTests(unittest.TestCase):
    def test_cohort_policy(self):
        data = json.loads((Path(feeds.FEEDS) / "_seer.json").read_text(encoding="utf-8"))
        source = data["types"]
        self.assertEqual(data["v"], feeds.SEER_VERSION)
        self.assertEqual(set(source), {t["k"] for t in feeds.TYPES if feeds.patient.rule(t).get("seer")})
        self.assertEqual(feeds.patient.seer_current(feeds.TYPES, source), source)
        self.assertEqual(source[ALL]["ages"], "all")
        self.assertNotIn("surv", source[ALL])
        self.assertNotIn("childhood-pheochromocytoma-and-paraganglioma-tumors", source)
        self.assertNotIn("surv", source[ATRT])
        self.assertEqual(source[ATRT]["ages"], "0–19")
        expected = {
            "chronic-lymphocytic-leukemia-cll": "clyl",
            "breast-cancer": "breast", "melanoma": "melan", "kidney-cancer": "kidrp",
            "liver-cancer": "livibd", "colon-cancer": "colorect", "rectal-cancer": "colorect",
            SCLC: "lungb", NSCLC: "lungb", "brain-tumors": "brain",
        }
        for k, slug in expected.items():
            self.assertEqual(source[k]["url"], "https://seer.cancer.gov/statfacts/html/" + slug + ".html")
            if slug in ("kidrp", "livibd", "colorect", "lungb", "brain"):
                self.assertTrue(source[k]["broader"])
        for k, field in [(ALL, {"surv": ["73.2%", "2016–2022"]}), (SCLC, {"broader": False}),
                         (ATRT, {"ages": "all"}), (NSCLC, {"url": source["melanoma"]["url"]})]:
            row = {**source[k], **field}
            self.assertEqual(feeds.patient.seer_current(feeds.TYPES, {k: row}), {})

    def test_parse_only_dated_rates_and_correct_page(self):
        header = "Lung and Bronchus Cancer"
        page = """<h1>Cancer Stat Facts: Lung and Bronchus Cancer</h1>
            <p>5-Year Relative Survival 10.0% 2011&ndash;2017</p>
            <p>The rate of new cases of lung and bronchus cancer was 12.3 per 100,000
            men and women per year based on 2019–2023 cases, age-adjusted.</p>"""
        with patch.object(feeds, "_clinical_page", return_value=page):
            stats = feeds._seer_page("test", header)
            self.assertEqual(stats["surv"], ["10.0%", "2011–2017"])
            self.assertEqual(stats["rate"], ["12.3", "men and women", "2019–2023"])
            with self.assertRaises(ValueError):
                feeds._seer_page("test", "Melanoma of the Skin")
        with patch.object(feeds, "_clinical_page", return_value=page.replace("2019–2023", "")):
            with self.assertRaises(ValueError):
                feeds._seer_page("test", header)

    def test_refresh_once_per_group_without_survival_leakage(self):
        def sample(url, name):
            return {"rate": ["2.1", "children" if "childbrain" in url else "men and women", "2018–2022"],
                    "surv": ["40%", "2016–2022"], "median": "38"}
        subset = [t for t in feeds.TYPES if t["k"] in {SCLC, NSCLC, ALL, ATRT}]
        with tempfile.TemporaryDirectory() as target, patch.object(feeds, "FEEDS", target), \
                patch.object(feeds, "TYPES", subset), patch.object(feeds.time, "sleep"), \
                patch.object(feeds, "_seer_page", side_effect=sample) as seen:
            self.assertEqual(feeds.build_seer(), 4)
            self.assertEqual(seen.call_count, 3)
            rows = json.loads((Path(target) / "_seer.json").read_text(encoding="utf-8"))["types"]
            self.assertNotIn("surv", rows[ALL])
            self.assertNotIn("surv", rows[ATRT])
            self.assertNotIn("median", rows[ATRT])
            self.assertEqual(rows[SCLC], rows[NSCLC])
            self.assertEqual(feeds.build_seer(), 4)
            self.assertEqual(seen.call_count, 3)


if __name__ == "__main__":
    unittest.main()
