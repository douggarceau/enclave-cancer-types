"""Resources for everyday readers: links only, to the listed sites, published only when checked."""
import json, os, re, sys, unittest
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import update_feeds as u  # noqa: E402
import controls as c  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Resources(unittest.TestCase):
    def test_curated_links_are_https_on_listed_sites(self):
        doc = u._resource_doc()
        for g in doc["groups"]:
            self.assertTrue(g["h"] and g["links"])
            for l in g["links"]:
                parts = u.urllib.parse.urlsplit(l["u"])
                self.assertEqual(parts.scheme, "https", l["u"])
                self.assertIn(parts.hostname, u.RESOURCE_HOSTS, l["u"])
                self.assertTrue(l["t"] and l["src"])
                text = l["t"] + " " + l["src"]
                self.assertNotRegex(text.lower(), r"\bfree\b")
                self.assertFalse(c.advice_phrases(text))

    def test_no_support_group_or_help_line_listings(self):
        text = json.dumps(u._resource_doc()).lower()
        self.assertNotRegex(text, r"support group|helpline|help line|hotline|recovery")

    def test_cancer_type_links_stay_on_listed_sites(self):
        for k, links in u._type_links().items():
            for l in links:
                self.assertIn(u.urllib.parse.urlsplit(l["u"]).hostname, u.RESOURCE_HOSTS, k)
            self.assertEqual(len({l["u"] for l in links}), len(links), k)

    def test_only_recently_answering_links_publish(self):
        now = datetime.now(timezone.utc)
        fresh = now.strftime("%Y-%m-%dT%H:%MZ")
        old = (now - timedelta(days=30)).strftime("%Y-%m-%dT%H:%MZ")
        state = {"https://www.cancer.gov/a": {"lastOk": fresh}, "https://www.cancer.gov/b": {"lastOk": old}, "https://www.cancer.gov/c": {"code": 404}}
        self.assertTrue(u._link_ok(state, "https://www.cancer.gov/a"))
        self.assertFalse(u._link_ok(state, "https://www.cancer.gov/b"))
        self.assertFalse(u._link_ok(state, "https://www.cancer.gov/c"))
        self.assertFalse(u._link_ok(state, "https://www.cancer.gov/never-checked"))
        self.assertTrue(u._link_ok({}, "https://clinicaltrials.gov/search?cond=Prostate%20Cancer"))


    def test_facility_links_publish_only_while_their_sites_answer(self):
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        old = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%MZ")
        self.assertTrue(u._facility_up({"https://x.org/": {"lastUp": now}}, "https://x.org/"))
        self.assertFalse(u._facility_up({"https://x.org/": {"lastUp": old, "code": 404}}, "https://x.org/"))
        self.assertFalse(u._facility_up({}, "https://never-checked.org/"))
        self.assertEqual(u._base_host("https://www.avl.nl/en"), "avl.nl")
        for url in u._facility_urls():
            self.assertTrue(url.startswith("https://"), url)


if __name__ == "__main__":
    unittest.main()
