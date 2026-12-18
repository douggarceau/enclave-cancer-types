"""Regression coverage for the December 18 PubMed and trial-feed audit."""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import update_feeds as u

TOPICS = {t["k"]:t for t in u.TYPES}
SMALL = TOPICS["small-cell-lung-cancer"]
HODGKIN = TOPICS["hodgkin-lymphoma"]
CHILD_HL = TOPICS["childhood-hodgkin-lymphoma"]
ADULT_ALL = TOPICS["acute-lymphoblastic-leukemia-all"]


def paper(title):
    return {"kind":"paper", "title":title, "pediatricQuery":True}


def trial(title, ages=("ADULT",), **extra):
    return {"kind":"trial", "id":"nct:NCT00000001", "title":title, "ageGroups":ages, **extra}


class RelevanceTests(unittest.TestCase):
    def test_query_and_post_filter(self):
        for topic, rejected, accepted in [
            (SMALL, ["Non-small-cell lung cancer", "Advanced NSCLC", "non‑small cell lung carcinoma",
                     "Small cell lung cancer and nonsmall cell lung cancer"],"Recurrent SCLC"),
            (HODGKIN, ["B-cell non-Hodgkin lymphoma","CLL/SLL or NHL","nonHodgkinLymphoma"],"Hodgkin’s lymphoma"),
            (CHILD_HL, ["Non-HodgkinLymphomas","NHL","Pediatric non–Hodgkin lymphoma"],"Childhood Hodgkin lymphoma")
        ]:
            pubmed = u._query_terms(topic)
            ctgov = u._query_terms(topic, registry=True)
            self.assertIn(" NOT (", pubmed)
            self.assertIn(" AND NOT (",ctgov)
            self.assertNotIn("[tiab]",ctgov)
            for exclusion in topic["exclude"]:
                self.assertIn('"'+exclusion+'"[tiab]',pubmed)
                self.assertIn('"'+exclusion+'"',ctgov)
            for title in rejected:
                self.assertFalse(u.feed_item_allowed(topic,paper(title)),title)
                self.assertFalse(u.feed_item_allowed(topic,trial(title,["ADULT","CHILD"])),title)
            self.assertTrue(u.feed_item_allowed(topic, paper(accepted)))
            self.assertTrue(u.feed_item_allowed(topic, trial(accepted,["ADULT","CHILD"])))
            self.assertFalse(u.feed_item_allowed(topic, trial("A generic oncology study",["CHILD","ADULT"])))

    def test_adult_demographics(self):
        for ages, lo, hi, allowed in [
            (["CHILD"],"", "17 Years", False),
            (["ADULT"], "", "365 Days", False),
            ([], "18 Years","",False),
            (["ADULT"],"20 Years","18 Years",False),
            (["ADULT","CHILD"],"1 Year","18 Years",True),
            (["OLDER_ADULT"],"65 Years","",True),
            (["ADULT"],"18 Years","unknown",False)]:
            self.assertEqual(u.feed_item_allowed(ADULT_ALL,trial("Acute lymphoblastic leukemia",ages,minAge=lo,maxAge=hi)),allowed)
        for title in ["Blinatumomab in Pediatric Acute Lymphoblastic Leukemia",
                      "Education for parents of children with acute lymphoblastic leukemia",
                      "Paediatric acute lymphocytic leukaemia"]:
            self.assertFalse(u.feed_item_allowed(ADULT_ALL,paper(title)))
            self.assertFalse(u.feed_item_allowed(ADULT_ALL,trial(title)))
        self.assertTrue(u.feed_item_allowed(ADULT_ALL,paper("Children and adults with acute lymphoblastic leukemia")))
        self.assertTrue(u.feed_item_allowed(TOPICS["sickle-cell-disease"],trial("Children with sickle cell disease",["CHILD"])))

    def test_registry_fallback_preserves_relevance_and_eligibility(self):
        import urllib.error
        child = {"identificationModule":{"nctId":"NCT00000003","briefTitle":"Recurrent SCLC"},
                 "statusModule":{"overallStatus":"RECRUITING","lastUpdatePostDateStruct":{"date":"2026-12-01"}},
                 "eligibilityModule":{"stdAges":["CHILD"],"maximumAge":"17 Years"}}
        rejected = urllib.error.HTTPError("https://clinicaltrials.gov",400,"Bad filter",{},None)
        page = {"studies":[{"protocolSection":child}]}
        with patch.object(u,"_adult_filter_supported",True), patch.object(u,"get",side_effect=[rejected,page,page]) as fetch:
            self.assertEqual(u.trials(SMALL),[])
            first,retry,second=[call.args[1] for call in fetch.call_args_list]
            self.assertIn("aggFilters",first)
            self.assertNotIn("aggFilters",retry)
            self.assertNotIn("aggFilters",second)
            self.assertEqual(first["query.cond"],retry["query.cond"])
            self.assertIn(" AND NOT ",second["query.cond"])

    def test_pubmed_failure_is_not_an_empty_result(self):
        with patch.object(u,"get",return_value={"error":"temporary failure"}):
            with self.assertRaises(ValueError):
                u.papers(SMALL)
        with patch.object(u,"get",side_effect=[{"esearchresult":{"idlist":["1"]}},{"result":{}}]):
            with self.assertRaises(ValueError):
                u.papers(SMALL)

    def test_registry_metadata_and_wrong_condition(self):
        label = "Recurrent Choroid Plexus Carcinoma"
        topic = TOPICS["childhood-choroid-plexus-tumor"]
        protocol = {"identificationModule":{"nctId":"NCT00000002","briefTitle":"Multi-disease CNS Study"},
                    "statusModule":{"overallStatus":"RECRUITING","lastUpdatePostDateStruct":{"date":"2026-12-01"}},
                    "eligibilityModule":{"stdAges":["CHILD"],"minimumAge":"3 Years"},"conditionsModule":{"conditions":[label]}}
        with patch.object(u, "get",return_value={"studies":[{"protocolSection":protocol}]}) as fetch:
            result = u.trials(topic)
            self.assertEqual(len(result),1)
            self.assertIn("Condition",fetch.call_args.args[1]["fields"])
            self.assertIn("Registered condition: " + label, result[0]["meta"])
            self.assertTrue(u.feed_item_allowed(topic,result[0]))
            protocol["conditionsModule"]["conditions"] = ["CNS tumors"]
            self.assertEqual(u.trials(topic),[])
            protocol["conditionsModule"]["conditions"] = [label]
            protocol["identificationModule"]["briefTitle"] = "Management of Severe Head Injury in Paediatrics"
            self.assertEqual(u.trials(topic),[])
        self.assertFalse(u.feed_item_allowed(TOPICS["childhood-adrenal-tumors"],
             trial("Clinical and Molecular Characteristics of Primary Aldosteronism",["CHILD","ADULT"],
                   matchedCondition="Adrenal tumor", meta="Registered condition: Adrenal tumor")))

    def test_thin_diagnoses(self):
        for slug,title in [
            ("gastrointestinal-carcinoid-tumors","Gastrointestinal neuroendocrine tumors"),
            ("childhood-carney-triad","Respiratory symptoms in a boy revealing Carney triad"),
            ("childhood-tectal-glioma","Pediatric tectal plate gliomas"),
            ("childhood-dysembryoplastic-neuroepithelial-tumor","Dysembryoplastic neuroepithelial tumours"),
            ("childhood-ganglioglioma","Gangliogliomas in children"),
            ("childhood-gliomatosis-cerebri","Gliomatosis cerebri in infants"),
            ("childhood-pleomorphic-xanthoastrocytoma","Pleomorphic xanthoastrocytoma in adolescents"),
            ("childhood-optic-nerve-glioma","Optic pathway gliomas"),
            ("childhood-thalamic-and-hypothalamic-astrocytoma","Thalamic pediatric gliomas")]:
            topic=TOPICS[slug]
            self.assertTrue(u.feed_item_allowed(topic,paper(title)),slug)
            self.assertFalse(u.feed_item_allowed(topic,paper("Pediatric brain tumors")),slug)
            with patch.object(u,"get",return_value={"esearchresult":{"idlist":[]}}) as fetch:
                u.papers(topic)
                self.assertGreater(fetch.call_args.args[1]["reldate"],30)
        self.assertIn("gastrointestinal neuroendocrine tumor",u._query_terms(TOPICS["gastrointestinal-carcinoid-tumors"]))

    def test_migration_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d, patch.object(u,"FEEDS",d),patch.object(u,"TYPES",[SMALL]):
            path=pathlib.Path(d,SMALL["k"]+".json")
            path.write_text(json.dumps({"name":SMALL["n"],"updated":"original date","items":[
                trial("Study of advanced NSCLC"),paper("Other disease"),paper("Small cell lung cancer")]}))
            self.assertEqual(u.purge_ineligible(), {SMALL["k"]:2})
            self.assertEqual(u.purge_ineligible(), {})
            self.assertEqual(json.loads(path.read_text()),{"name":SMALL["n"],"updated":"original date",
                                                         "items":[paper("Small cell lung cancer")]})


if __name__=="__main__":
    unittest.main()
