from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
EXPERIMENTS = PROJECT_ROOT / "experiments"
for folder in (SCRIPT_DIR, EXPERIMENTS / "E02_who_unique_symptoms",
               EXPERIMENTS / "E03_ddxplus_symptom_summary", EXPERIMENTS / "E04_symptom_lexicon"):
    sys.path.insert(0, str(folder))

import build_ddxplus_symptom_summary as ddx
import direct_match
import extract_who_unique_symptoms as who
import upload_dataset_to_hf as uploader


class EvidenceParsingTests(unittest.TestCase):
    def test_parse_evidences_groups_binary_categorical_and_multichoice(self):
        parsed = ddx.parse_evidences("['E_1', 'E_2_@_V_1', 'E_2_@_V_2']")
        self.assertEqual(parsed, {"E_1": [None], "E_2": ["V_1", "V_2"]})

    def test_parse_evidences_rejects_non_list(self):
        with self.assertRaises(ValueError):
            ddx.parse_evidences("{'E_1': 'value'}")

    def test_summary_counts_patients_and_multichoice_values(self):
        conditions = {
            "Condition": {
                "cond-name-eng": "Condition",
                "icd10-id": "X00",
                "severity": 1,
                "symptoms": {"binary": {}, "choice": {}},
            }
        }
        evidences = {
            "E_1": {"data_type": "B"},
            "E_2": {
                "data_type": "M",
                "default_value": "V_0",
                "value_meaning": {
                    "V_1": {"en": "one"},
                    "V_2": {"en": "two"},
                },
            },
        }
        output = ddx.build_output(conditions, evidences, {"E_1": "binary", "E_2": "choice"})
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "patients.csv"
            path.write_text(
                'PATHOLOGY,EVIDENCES\n'
                'Condition,"[\'E_1\', \'E_2_@_V_1\', \'E_2_@_V_2\']"\n'
                'Condition,"[\'E_2_@_V_1\']"\n',
                encoding="utf-8",
            )
            ddx.process_patient_file(
                path, output, {"Condition": "Condition"},
                {"binary": "E_1", "choice": "E_2"}, evidences,
                include_defaults=True,
            )
        ddx.finalize_output(output, {"binary": "E_1", "choice": "E_2"}, evidences)
        record = output["Condition"]
        self.assertEqual(record["patient_count"], 2)
        self.assertEqual(record["symptoms"]["binary"]["count"], 1)
        self.assertEqual(record["symptoms"]["choice"]["value_counts"], {
            "one (V_1)": 2,
            "two (V_2)": 1,
        })

    def test_symptoms_json_maps_to_all_condition_symptoms(self):
        conditions = ddx.load_json(PROJECT_ROOT / "data/release_conditions.json")
        evidences = ddx.load_json(PROJECT_ROOT / "data/release_evidences.json")
        symptoms = ddx.load_json(PROJECT_ROOT / "results/symptoms/symptoms.json")
        mapping = ddx.evidence_code_to_symptom_name(evidences, symptoms)
        condition_symptoms = {
            symptom
            for condition in conditions.values()
            for symptom in condition.get("symptoms", {})
        }
        self.assertTrue(condition_symptoms.issubset(set(mapping.values())))


class WHOExtractionTests(unittest.TestCase):
    def test_preserves_first_encounter_order_and_deduplicates(self):
        data = {"questions": [{"symptoms": ["a", "b"]}, {"symptoms": ["b", "c"]}]}
        self.assertEqual(who.extract_unique_symptoms(data), ["a", "b", "c"])

    def test_regenerated_list_matches_checked_in_artifact(self):
        source = ddx.load_json(PROJECT_ROOT / "results/WHO/WHO_data.json")
        expected = [
            line.strip()
            for line in (PROJECT_ROOT / "results/WHO/WHO_unique_symptoms.txt")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip()
        ]
        self.assertEqual(who.extract_unique_symptoms(source), expected)


class UploadScopeTests(unittest.TestCase):
    def test_upload_targets_are_limited_to_data_and_results(self):
        self.assertEqual(uploader.REPO_ID, "haibou1/clinical_triage")
        self.assertEqual(uploader.UPLOAD_FOLDERS, ("data", "results"))
        listed = [name for name, _ in uploader.files_to_upload()]
        self.assertTrue(listed)
        self.assertTrue(all(name.startswith(("data/", "results/")) for name in listed))

    def test_upload_path_must_stay_inside_data_or_results(self):
        self.assertEqual(uploader.resolve_upload_path("results/symptoms"), "results/symptoms")
        for bad in ("scripts", "experiments", "results/../scripts", "/etc"):
            with self.assertRaises(ValueError):
                uploader.resolve_upload_path(bad)


sys.path.insert(0, str(PROJECT_ROOT / "experiments/E01_symptom_questions"))
import build_questions as e01  # noqa: E402


class SymptomQuestionsTests(unittest.TestCase):
    def real_inputs(self):
        return (e01.load_json(e01.SYMPTOMS), e01.load_json(e01.EVIDENCES),
                e01.collect_who_criteria(e01.load_json(e01.WHO_DATA)), e01.load_yaml(e01.SOURCE))

    def test_real_build_has_all_keys_and_no_errors(self):
        symptoms, evidences, who_criteria, source = self.real_inputs()
        entries, errors, _ = e01.build(symptoms, evidences, who_criteria, source)
        self.assertEqual(errors, [])
        self.assertEqual(len(entries), len(symptoms))
        for entry in entries.values():
            self.assertTrue(all(entry["question"][lang] for lang in e01.LANGS))

    def test_build_is_byte_identical(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            self.assertEqual(e01.main(["--output", one]), 0)
            self.assertEqual(e01.main(["--output", two]), 0)
            for name in (e01.OUTPUT_JSON, e01.OUTPUT_REPORT):
                self.assertEqual((Path(one) / name).read_bytes(), (Path(two) / name).read_bytes())

    def test_missing_key_and_wrong_origin_are_errors(self):
        symptoms, evidences, who_criteria, source = self.real_inputs()
        source = dict(source)
        del source["toux"]
        source["snake bite"] = {**source["snake bite"], "origin": "ddxplus"}
        _, errors, _ = e01.build(symptoms, evidences, who_criteria, source)
        self.assertTrue(any(e.startswith("toux:") and "missing" in e for e in errors))
        self.assertTrue(any(e.startswith("snake bite:") and "origin" in e for e in errors))


sys.path.insert(0, str(PROJECT_ROOT / "experiments/E05_abstract_symptoms"))
import build_abstract as e05  # noqa: E402


class AbstractSymptomsTests(unittest.TestCase):
    def setUp(self):
        self.symptoms = e05.load_json(e05.SYMPTOMS)
        self.source = e05.load_yaml(e05.SOURCE)

    def test_real_build_has_all_keys_and_no_errors(self):
        entries, errors = e05.build(self.symptoms, self.source)
        self.assertEqual(errors, [])
        self.assertEqual(list(entries), list(self.symptoms))

    def test_each_code_converts_to_a_form_and_back(self):
        entries, _ = e05.build(self.symptoms, self.source)
        codec = e05.Codec(entries)
        for code in codec.codes:
            self.assertEqual(codec.decode(codec.encode(code)), code)
        self.assertEqual(codec.encode("E_55_@_V_159"),
                         {"concepts": ["pain"], "attributes": {"location": "breast(R)"}})

    def test_build_is_byte_identical(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            self.assertEqual(e05.main(["--output", one]), 0)
            self.assertEqual(e05.main(["--output", two]), 0)
            for name in (e05.OUTPUT_JSON, e05.OUTPUT_REPORT):
                self.assertEqual((Path(one) / name).read_bytes(), (Path(two) / name).read_bytes())

    def test_specific_keys_have_their_general_key_as_parent(self):
        entries, _ = e05.build(self.symptoms, self.source)
        for key, parents in {"snake bite": ["animal bite"], "animal bite": [],
                             "hypothermia": ["low temperature"], "neck swelling": ["oedeme"],
                             "high temperature": ["fievre"], "high heart rate": [],
                             "young infant": [], "pregnancy trauma": ["pregnancy", "trauma"]}.items():
            self.assertEqual(entries[key]["parents"], parents, key)

    def test_wrong_parents_are_errors(self):
        for key, parent, message in (("toux", "no such key", "unknown parent"),
                                     ("snake bite", "animal bite", "already shows"),
                                     ("animal bite", "snake bite", "cycle")):
            source = {**self.source, key: {**self.source[key], "parent": parent}}
            _, errors = e05.build(self.symptoms, source)
            self.assertTrue(any(message in e for e in errors), (key, errors))

    def test_missing_key_same_form_and_missing_slot_are_errors(self):
        source = dict(self.source)
        del source["toux"]
        source["fievre"] = source["friss"]
        source["douleurxx_intens"] = {"type": "attribute", "concept": "pain"}
        _, errors = e05.build(self.symptoms, source)
        self.assertTrue(any(e.startswith("toux:") and "missing" in e for e in errors))
        self.assertTrue(any("same abstract form" in e and "fievre" in e for e in errors))
        self.assertTrue(any(e.startswith("douleurxx_intens:") and "slots" in e for e in errors))


class DirectMatchTests(unittest.TestCase):
    LEXICON = {"keys": {
        "douleurxx": {"label_en": "pain", "forms": {"fr": ["j'ai mal", "mal à la"], "en": ["pain"]}},
        "gorge_dlr": {"label_en": "sore throat", "forms": {"fr": ["mal à la gorge"], "dz_ar": ["وجع في الحلق"]}},
        "toux": {"label_en": "cough", "forms": {"dz_lat": ["k7a"], "dz_ar": ["الكحة"], "ar": ["سعال"]}},
        "oedeme": {"label_en": "swelling", "forms": {"en": ["swollen"]}},
        "oedeme_endroitducorps": {"label_en": "swelling location", "forms": {"en": ["swollen"]}},
    }}

    def keys(self, text):
        return [m.key for m in direct_match.Matcher(self.LEXICON).match(text)]

    def test_code_switching_sentence(self):
        self.assertEqual(self.keys("Salam 3andi k7a, et j'ai mal à la gorge"), ["toux", "gorge_dlr"])

    def test_longest_match_wins_over_overlap(self):
        self.assertEqual(self.keys("j'ai mal a la gorge"), ["gorge_dlr"])
        self.assertEqual(self.keys("j'ai mal"), ["douleurxx"])

    def test_case_accents_and_punctuation(self):
        self.assertEqual(self.keys("J AI MAL À LA GORGE!!"), ["gorge_dlr"])

    def test_whole_words_only(self):
        self.assertEqual(self.keys("painting a k7ab"), [])

    def test_arabic_prefixes_and_diacritics(self):
        self.assertEqual(self.keys("والكحة"), ["toux"])
        self.assertEqual(self.keys("كحة"), [])  # كحة is not a form, only الكحة
        self.assertEqual(self.keys("سُعال"), ["toux"])
        self.assertEqual(self.keys("وجع في الحلق"), ["gorge_dlr"])

    def test_shared_form_flags_both_keys(self):
        self.assertEqual(self.keys("swollen"), ["oedeme", "oedeme_endroitducorps"])

    def test_match_offsets_point_to_original_text(self):
        text = "Hier: MAL À LA GORGE."
        m = direct_match.Matcher(self.LEXICON).match(text)[0]
        self.assertEqual(text[m.start:m.end], "MAL À LA GORGE")

    def test_blocked_patient_is_a_no_for_obstipation(self):
        matcher = direct_match.Matcher.from_file()
        for text, negated in (("I can't pass gas since yesterday", True), ("ما نخرجش", True),
                              ("لا أستطيع التبرز", True), ("je ne passe plus de gaz", True),
                              ("kerchi m7bousa", True), ("I can still pass gas", False),
                              ("je passe encore des gaz", False)):
            found = [(m.key, m.negated) for m in matcher.match(text)]
            self.assertEqual(found, [("obstipation", negated)], text)

    def test_real_lexicon_loads_and_matches(self):
        matcher = direct_match.Matcher.from_file()
        self.assertIn("fievre", [m.key for m in matcher.match("rani s5oun")])


class FuzzyMatchTests(unittest.TestCase):
    LEXICON = {"keys": {
        "toux": {"label_en": "cough", "forms": {"dz_lat": ["k7a"]}},
        "fievre": {"label_en": "fever", "forms": {"en": ["fever"], "dz_lat": ["s5ana"]}},
        "dyspn": {"label_en": "dyspnea", "forms": {"en": ["difficulty breathing"]}},
        "douleurxx": {"label_en": "pain", "forms": {"en": ["pain"]}},
    }}

    def found(self, text, fuzzy=True):
        matcher = direct_match.Matcher(self.LEXICON, fuzzy=fuzzy)
        return [(m.key, m.fuzzy) for m in matcher.match(text)]

    def test_arabizi_variants_fold_to_one_spelling(self):
        self.assertEqual(self.found("kha"), [("toux", True)])
        self.assertEqual(self.found("skhana"), [("fievre", True)])

    def test_spelling_errors_in_long_words(self):
        self.assertEqual(self.found("feverr"), [("fievre", True)])
        self.assertEqual(self.found("difficulty breating"), [("dyspn", True)])

    def test_short_words_need_an_exact_match(self):
        self.assertEqual(self.found("main"), [])
        self.assertEqual(self.found("painted"), [])

    def test_exact_match_is_not_marked_fuzzy(self):
        self.assertEqual(self.found("fever"), [("fievre", False)])

    def test_fuzzy_is_off_by_default(self):
        self.assertEqual(self.found("feverr", fuzzy=False), [])

    def test_distance_with_transposition(self):
        self.assertEqual(direct_match.distance("fevre", "fever", 2), 1)
        self.assertEqual(direct_match.distance("abc", "xyz", 1), 2)


if __name__ == "__main__":
    unittest.main()
