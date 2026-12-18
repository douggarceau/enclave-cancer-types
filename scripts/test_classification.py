"""Registry classification: subtype protection, context, age and traceability."""
import json, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import classify as dx  # noqa: E402

REG = dx.Registry(path="/nonexistent")  # curated seeds only: deterministic offline


def run(key, title, **kw):
    return dx.classify(REG, key, dict({"title": title, "signals": True}, **kw))


class Subtypes(unittest.TestCase):
    def test_small_cell_never_takes_non_small_cell(self):
        r = run("small-cell-lung-cancer", "Osimertinib in EGFR-mutant non-small cell lung cancer")
        self.assertEqual(r["decision"], "reject")
        self.assertEqual(r["rule"], "subtype-protection")

    def test_non_small_cell_never_takes_small_cell(self):
        self.assertEqual(run("non-small-cell-lung-cancer", "Tarlatamab for relapsed small cell lung cancer")["decision"], "reject")

    def test_each_subtype_accepts_its_own(self):
        self.assertEqual(run("small-cell-lung-cancer", "Tarlatamab for relapsed small cell lung cancer")["decision"], "accept")
        self.assertEqual(run("non-small-cell-lung-cancer", "Pembrolizumab with or without chemotherapy in NSCLC",
                             abstract="Patients with advanced non-small cell lung cancer were randomized.")["decision"], "accept")

    def test_conflicting_subtype_in_title_is_quarantined(self):
        r = run("small-cell-lung-cancer", "Durvalumab in non-small cell lung cancer",
                abstract="Unlike small cell lung cancer, these tumors responded.")
        self.assertEqual(r["decision"], "quarantine")
        self.assertEqual(r["rule"], "subtype-conflict")

    def test_hodgkin_is_not_non_hodgkin(self):
        self.assertEqual(run("hodgkin-lymphoma", "Outcomes of non-Hodgkin lymphoma in adults")["decision"], "reject")
        self.assertEqual(run("non-hodgkin-lymphoma", "Brentuximab in classical Hodgkin lymphoma")["decision"], "reject")

    def test_narrower_diagnosis_counts_for_broader(self):
        r = run("non-small-cell-lung-cancer", "Amivantamab in EGFR-mutant lung cancer")
        self.assertEqual(r["decision"], "accept")

    def test_broader_term_does_not_identify_subtype(self):
        self.assertEqual(run("childhood-germinoma", "Outcomes of pediatric germ cell tumors")["decision"], "reject")
        self.assertEqual(run("childhood-pilocytic-astrocytoma", "Low-grade glioma in children")["decision"], "reject")

    def test_shared_mesh_heading_is_not_subtype_evidence(self):
        # "Astrocytoma" is listed for two diagnoses, so it cannot identify anaplastic astrocytoma.
        self.assertNotIn("Astrocytoma", REG.mesh_labels("childhood-anaplastic-astrocytoma"))
        self.assertIn("Medulloblastoma", REG.mesh_labels("childhood-medulloblastoma"))
        r = run("childhood-medulloblastoma", "Outcomes after craniospinal irradiation", mesh=["Medulloblastoma"], checkTags=["Child"])
        self.assertEqual(r["decision"], "accept")


class Context(unittest.TestCase):
    def test_exclusion_context_is_quarantined(self):
        r = run("melanoma", "Adjuvant therapy in cutaneous carcinoma excluding melanoma")
        self.assertEqual(r["decision"], "quarantine")
        self.assertEqual(r["rule"], "context")

    def test_with_or_without_is_not_negation(self):
        self.assertEqual(run("breast-cancer", "Radiotherapy with or without boost in breast cancer")["decision"], "accept")

    def test_non_prefix(self):
        self.assertEqual(run("thymoma-thymic-malignancies", "Immunosuppressants in non-thymoma myasthenia gravis")["decision"], "quarantine")

    def test_singular_and_plural(self):
        self.assertEqual(run("childhood-germ-cell-tumors", "Chemotherapy for high risk pediatric germ cell tumor")["decision"], "accept")
        self.assertEqual(run("histiocytosis", "Emapalumab in secondary hemophagocytic lymphohistiocytosis")["decision"], "accept")
        self.assertEqual(run("myeloproliferative-neoplasms-mpns", "Sapablursen in polycythemia vera")["decision"], "accept")

    def test_no_mention_with_full_indexing_is_rejected(self):
        self.assertEqual(run("melanoma", "Venetoclax pharmacokinetics in rat plasma", abstract="A UHPLC assay.")["rule"], "no-evidence")

    def test_title_only_record_is_provisional(self):
        r = dx.classify(REG, "melanoma", {"title": "A new assay", "signals": False})
        self.assertEqual(r["rule"], "query-match-provisional")

    def test_uppercase_title_does_not_match_abbreviation(self):
        self.assertEqual(run("childhood-multiple-endocrine-neoplasia-men", "OUTCOMES IN MEN WITH PROSTATE CANCER")["decision"], "reject")


class Ages(unittest.TestCase):
    def test_adult_only_study_rejected_from_pediatric_page(self):
        r = run("childhood-medulloblastoma", "Medulloblastoma in adults: a series", checkTags=["Adult", "Middle Aged"])
        self.assertEqual((r["decision"], r["rule"]), ("reject", "population"))

    def test_child_only_study_rejected_from_adult_page(self):
        r = run("acute-myeloid-leukemia-aml", "Acute myeloid leukemia outcomes", checkTags=["Child", "Infant"])
        self.assertEqual(r["rule"], "population")

    def test_childhood_cancer_survivors_stay_on_pediatric_page(self):
        r = run("childhood-hodgkin-lymphoma", "Breast cancer among survivors of childhood Hodgkin lymphoma", checkTags=["Adult"])
        self.assertEqual(r["decision"], "accept")

    def test_adolescents_alone_are_not_adult_evidence(self):
        self.assertEqual(run("hodgkin-lymphoma", "Hodgkin lymphoma care", checkTags=["Adolescent"])["decision"], "accept")


class Traceability(unittest.TestCase):
    def test_decisions_name_rule_version_and_evidence(self):
        r = run("small-cell-lung-cancer", "Lurbinectedin in small cell lung cancer")
        self.assertEqual(r["v"], REG.version)
        self.assertEqual(r["rule"], "specific-mention")
        self.assertTrue(r["evidence"][0].startswith("title:"))

    def test_registry_seeds_cover_every_diagnosis(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        types = {t["k"] for t in json.load(open(os.path.join(root, "data", "types.json"), encoding="utf-8"))}
        self.assertEqual(types, set(REG.by_key))
        for d in REG.doc["diagnoses"]:
            for other in d["exclusiveWith"] + d["narrowerThan"] + d["populationVariantOf"]:
                self.assertIn(other, REG.by_key, d["key"])
            self.assertNotIn(d["key"], d["exclusiveWith"])
            self.assertIn(d["population"], ("adult", "pediatric", "all-ages"))


if __name__ == "__main__":
    unittest.main()
