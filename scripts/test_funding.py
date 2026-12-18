"""Offline checks for the NIH award sample and PubMed author queries."""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import update_feeds as feeds


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.h = next(t for t in feeds.TYPES if t["k"] == "childhood-hodgkin-lymphoma")
        self.s = next(t for t in feeds.TYPES if t["k"] == "small-cell-lung-cancer")

    def test_population_and_subtype(self):
        self.assertEqual(feeds._award_scope(self.h, "Pediatric Hodgkin lymphoma", ""), (True, False))
        self.assertEqual(feeds._award_scope(self.h, "Hodgkin lymphoma", "A study in children with Hodgkin lymphoma."), (True, True))
        for title in ["Pediatric non-Hodgkin lymphoma", "Adult Hodgkin lymphoma", "Hodgkin lymphoma"]:
            self.assertFalse(feeds._award_scope(self.h, title, "Studies in children. Research in adults.")[0])
        self.assertFalse(feeds._award_scope(self.s, "Study of non-small cell lung cancer", "")[0])
        self.assertTrue(feeds._award_scope(self.s, "Study of small-cell lung cancer", "")[0])

    def test_project_selection(self):
        def result(url, raw, timeout=0):
            c = json.loads(raw)["criteria"]
            fy = c["fiscal_years"][0]
            self.assertEqual(c["fiscal_years"], [fy, fy - 1])
            self.assertFalse(c.get("include_active_projects"))
            return json.dumps({"results": [
                {"appl_id": i, "project_num": n, "project_title": "Pediatric Hodgkin lymphoma",
                 "fiscal_year": y, "award_amount": a}
                for i, n, y, a in [(1,"1R01CA01-01",fy-1,900), (2,"5R01CA01-02",fy,200),
                                    (3,"1R01CA02-01",fy,400), (4,"1R01CA03-01",fy-2,700)]
            ]}).encode()
        with tempfile.TemporaryDirectory() as d, patch.object(feeds, "FEEDS", d), \
                patch.object(feeds,"TYPES",[self.h]), patch.object(feeds,"_fetch",side_effect=result), \
                patch.object(feeds.time, "sleep"):
            self.assertEqual(feeds.build_funded(), 1)
            saved = json.loads(pathlib.Path(d,"funded",self.h["k"]+".json").read_text())
            self.assertEqual([p["id"] for p in saved["items"]], ["3","2"])

    def test_expert_query(self):
        with tempfile.TemporaryDirectory() as d, patch.object(feeds, "FEEDS", d), \
                patch.object(feeds, "TYPES", [self.h,self.s]), \
                patch.object(feeds, "get", return_value={"esearchresult":{"idlist":[],"count":0}}) as get:
            self.assertEqual(feeds.build_experts(),2)
            h,s = [c.args[1]["term"] for c in get.call_args_list]
            self.assertIn('NOT ("non-hodgkin"',h)
            self.assertIn('child*',h)
            self.assertIn('NOT ("non-small cell"',s)

if __name__ == "__main__":
    unittest.main()
