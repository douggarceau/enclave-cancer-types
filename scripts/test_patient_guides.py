"""Verify explicit guide associations, cache refresh and NCI list parsing offline."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import patient_sources as p
import update_feeds as u


class PatientGuides(unittest.TestCase):
    def test_coverage_and_exact_guide(self):
        for t in u.TYPES:
            r = p.rule(t)
            rec = json.loads((Path(u.FEEDS) / "patient" / (t["k"] + ".json")).read_text(encoding="utf-8"))
            self.assertEqual(rec, p.sanitize(t, rec))
            self.assertTrue(rec.get("description") or (rec.get("mlp") or {}).get("summary")
                            or rec.get("gen", {}).get("paras"), t["k"])
            guide = r.get("nci", {})
            direct = guide and not guide["related"] and guide["patient"].endswith("-pdq")
            if direct:
                self.assertEqual(rec["pdq"]["url"], guide["patient"])
                self.assertTrue(rec["pdq"]["secs"][0]["pts"])
            else:
                self.assertNotIn("pdq", rec, t["k"])

    def test_related_guides_and_names(self):
        for key in ("childhood-myelodysplastic-syndrome-mds", "childhood-chronic-myeloid-leukemia-cml",
                    "juvenile-myelomonocytic-leukemia-jmml"):
            self.assertTrue(p.RULES[key]["nci"]["related"])
            self.assertTrue(p.RULES[key]["nci"]["patient"].endswith("/child-aml-treatment-pdq"))
        self.assertTrue(p.RULES["histiocytosis"]["nci"]["related"])
        self.assertTrue(p.RULES["egfr-mutant-lung-cancer"]["nci"]["related"])
        self.assertEqual(p.RULES["thyroid-cancer"]["nci"]["t"], "Thyroid Cancer Treatment")
        self.assertTrue(p.RULES["pancreatic-cancer"]["nci"]["patient"].endswith("/pancreatic/treatment"))

    def test_separate_check_for_revised_prose_guide(self):
        t = next(t for t in u.TYPES if t["k"] == "childhood-acute-lymphoblastic-leukemia-all")
        with tempfile.TemporaryDirectory() as d, patch.object(u, "TYPES", [t]), patch.object(u, "FEEDS", d), \
                patch.object(u.time, "sleep"), patch.object(u, "_clinical_page", return_value="<h2>What is childhood ALL?</h2>") as page:
            path = Path(d) / "patient" / (t["k"]+".json")
            p.save(path, {"type": t["n"], "fetched": u._now()})
            self.assertEqual(u.build_patient(), 1)
            self.assertEqual(u.build_patient(), 0)
            self.assertEqual(page.call_count, 1)
            rec = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(rec["pdq"]["paraphrased"])
            self.assertIn("ALL", rec["description"])

    def test_nested_examples_dont_merge_into_parent(self):
        html = ("<h2>General information</h2><h3>Key Points</h3><ul><li>Several kinds exist."
                "<ul><li>Germinoma</li></ul></li><li>Another statement.</li></ul>")
        with patch.object(u, "_clinical_page", return_value=html):
            self.assertEqual(u._pdq_points("url"), [{"h": "General information",
                                                     "pts": ["Several kinds exist.", "Another statement."]}])


if __name__ == "__main__":
    unittest.main()
