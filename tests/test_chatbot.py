import io
import tempfile
import unittest
from pathlib import Path

from chatbot import RulesError, age_group, age_band, load_rules, parse_age, run_chat
from knowledge.symptoms import load_symptom_catalog, validate_rule_symptoms


class ScriptedAnswers:
    def __init__(self, age="40y", pregnancy="no", matching_answers=None, default="no"):
        self.age = age
        self.pregnancy = pregnancy
        self.matching_answers = matching_answers or {}
        self.default = default
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        lowered = prompt.casefold()
        if "fictional case age" in lowered:
            return self.age
        if "is the fictional patient pregnant" in lowered:
            return self.pregnancy
        for phrase, answer in self.matching_answers.items():
            if phrase in lowered:
                return answer
        return self.default


class ChatbotRulesTests(unittest.TestCase):
    def test_age_groups_and_infant_age_bands(self):
        self.assertEqual(age_group(parse_age("12y")), "adult_12_plus")
        self.assertEqual(age_group(parse_age("11y")), "child_under_12")
        self.assertEqual(age_band(parse_age("5m")), "under_1")
        self.assertEqual(age_band(parse_age("3y")), "1_to_4")
        self.assertEqual(age_band(parse_age("7y")), "5_to_11")
        with self.assertRaises(ValueError):
            parse_age("0")

    def test_rules_include_both_official_age_groups_and_source_links(self):
        rules = load_rules()
        self.assertEqual(set(rules["age_groups"]), {"adult_12_plus", "child_under_12"})
        self.assertEqual(len(rules["source_documents"]), 3)
        for population in rules["age_groups"].values():
            self.assertTrue(population["red"]["questions"])
            self.assertTrue(population["yellow"]["questions"])
            self.assertTrue(population["high_risk_vitals"])
        questions = []

        def collect_questions(value):
            if isinstance(value, dict):
                if "question" in value:
                    questions.append(value)
                for child in value.values():
                    collect_questions(child)
            elif isinstance(value, list):
                for child in value:
                    collect_questions(child)

        collect_questions(rules["age_groups"])
        self.assertTrue(questions)
        self.assertTrue(all("symptoms" in question and "id" not in question for question in questions))
        self.assertFalse(any(key in rules for key in ("disclaimer", "not_for", "warning")))

    def test_rule_symptom_labels_use_the_canonical_catalog(self):
        rules = load_rules()
        rule_symptoms = set()

        def collect_symptoms(value):
            if isinstance(value, dict):
                if "question" in value:
                    rule_symptoms.update(value["symptoms"])
                for child in value.values():
                    collect_symptoms(child)
            elif isinstance(value, list):
                for child in value:
                    collect_symptoms(child)

        collect_symptoms(rules["age_groups"])
        self.assertTrue(rule_symptoms.issubset(load_symptom_catalog()))
        self.assertIn("abdominal pain", rule_symptoms)

    def test_rule_symptom_validation_rejects_unknown_labels(self):
        with self.assertRaisesRegex(ValueError, "missing from the catalog"):
            validate_rule_symptoms({"symptoms": ["not a catalog symptom"]})

    def test_adult_red_flag_routes_to_resuscitation(self):
        answers = ScriptedAnswers(matching_answers={"is the person unresponsive": "yes"})
        output = io.StringIO()
        run_chat(load_rules(), input_fn=answers, output=output)

        self.assertIn("Result: RED", output.getvalue())
        self.assertIn("Matched symptom(s): unresponsiveness", output.getvalue())
        self.assertIn("who_iitt_adult", output.getvalue())

    def test_adult_any_two_rule_routes_to_red(self):
        answers = ScriptedAnswers(matching_answers={
            "is there altered mental status": "yes",
            "is there a stiff neck": "yes",
        })
        output = io.StringIO()
        run_chat(load_rules(), input_fn=answers, output=output)

        self.assertIn("Result: RED", output.getvalue())
        self.assertIn("altered mental status", output.getvalue())
        self.assertIn("stiff neck", output.getvalue())

    def test_adult_over_50_chest_pain_case_routes_to_red(self):
        answers = ScriptedAnswers(age="51y", matching_answers={"is there acute chest or abdominal pain": "yes"})
        output = io.StringIO()
        run_chat(load_rules(), input_fn=answers, output=output)

        self.assertIn("Result: RED", output.getvalue())
        self.assertIn("chest pain", output.getvalue())
        self.assertIn("abdominal pain", output.getvalue())

    def test_pediatric_infant_younger_than_eight_days_is_red(self):
        answers = ScriptedAnswers(age="7d")
        output = io.StringIO()
        run_chat(load_rules(), input_fn=answers, output=output)

        self.assertIn("Result: RED", output.getvalue())
        self.assertIn("newborn", output.getvalue())
        self.assertFalse(any("pregnant" in prompt.casefold() for prompt in answers.prompts))

    def test_pediatric_infant_from_eight_days_to_six_months_is_yellow(self):
        output = io.StringIO()
        run_chat(load_rules(), input_fn=ScriptedAnswers(age="8d"), output=output)

        self.assertIn("Result: YELLOW", output.getvalue())
        self.assertIn("young infant", output.getvalue())
        self.assertIn("who_iitt_child", output.getvalue())

    def test_pediatric_under_two_month_temperature_case_routes_to_red(self):
        answers = ScriptedAnswers(age="1m", matching_answers={"temperature below 36": "yes"})
        output = io.StringIO()
        run_chat(load_rules(), input_fn=answers, output=output)

        self.assertIn("Result: RED", output.getvalue())
        self.assertIn("high temperature", output.getvalue())

    def test_child_specific_any_two_dehydration_signs_routes_to_red(self):
        answers = ScriptedAnswers(age="3y", matching_answers={
            "is there lethargy": "yes",
            "are the eyes sunken": "yes",
        })
        output = io.StringIO()
        run_chat(load_rules(), input_fn=answers, output=output)

        self.assertIn("Result: RED", output.getvalue())
        self.assertIn("altered mental status", output.getvalue())
        self.assertIn("sunken eyes", output.getvalue())

    def test_pediatric_yellow_symptom_routes_to_treatment_area(self):
        answers = ScriptedAnswers(age="3y", matching_answers={"is there dehydration": "yes"})
        output = io.StringIO()
        run_chat(load_rules(), input_fn=answers, output=output)

        self.assertIn("Result: YELLOW", output.getvalue())
        self.assertIn("dehydration", output.getvalue())

    def test_child_vital_question_uses_correct_age_band(self):
        answers = ScriptedAnswers(age="3y", matching_answers={
            "respiratory rate in the who high range for age 1–4 years": "yes",
        })
        output = io.StringIO()
        run_chat(load_rules(), input_fn=answers, output=output)

        self.assertIn("Result: CLINICAL_REVIEW", output.getvalue())
        self.assertIn("high respiratory rate", output.getvalue())

    def test_uncertain_red_answer_requires_review(self):
        answers = ScriptedAnswers(age="40y", matching_answers={"is stridor present": "unsure"})
        output = io.StringIO()
        run_chat(load_rules(), input_fn=answers, output=output)

        self.assertIn("Result: CLINICAL_REVIEW", output.getvalue())
        self.assertNotIn("Result: YELLOW", output.getvalue())
        self.assertNotIn("Result: GREEN", output.getvalue())

    def test_all_negative_adult_case_reaches_green_waiting_area(self):
        output = io.StringIO()
        run_chat(load_rules(), input_fn=ScriptedAnswers(age="40y"), output=output)

        self.assertIn("Result: GREEN", output.getvalue())
        self.assertIn("low-acuity or waiting area", output.getvalue())

    def test_rules_loader_reports_invalid_json(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rules.json"
            path.write_text("{", encoding="utf-8")
            with self.assertRaisesRegex(RulesError, "not valid JSON"):
                load_rules(path)


if __name__ == "__main__":
    unittest.main()
