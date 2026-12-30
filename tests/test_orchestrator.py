import unittest

from orchestrator import (
    PathologyPrediction,
    TriageModelUnavailableError,
    build_model_input,
    check_triage_rules,
    evaluate_turn,
    get_localized_question,
    load_symptoms,
)


RULES = {
    "age_groups": {
        "adult_12_plus": {
            "red": {
                "questions": [{"symptoms": ["unresponsiveness"]}],
                "any_two_groups": [
                    {
                        "minimum_yes": 2,
                        "questions": [
                            {"symptoms": ["altered mental status"]},
                            {"symptoms": ["stiff neck"]},
                        ],
                    }
                ],
            },
            "yellow": {"questions": [{"symptoms": ["dehydration"]}]},
            "green": {"questions": [{"symptoms": ["mild cough"]}]},
        },
        "child_under_12": {
            "red": {"questions": [{"symptoms": ["newborn"]}]},
            "yellow": {"questions": []},
        },
    }
}
TEST_SYMPTOMS = (
    "unresponsiveness",
    "altered mental status",
    "stiff neck",
    "dehydration",
    "mild cough",
    "newborn",
)


class OrchestratorTests(unittest.TestCase):
    def test_feature_vector_uses_every_catalog_symptom(self):
        names = load_symptoms()
        features = build_model_input(["adp_dlr"], ["active labour"])

        self.assertEqual(set(features), set(names))
        self.assertIn("abdominal pain", names)
        self.assertEqual(features["adp_dlr"], "1")
        self.assertEqual(features["active labour"], "0")
        self.assertEqual(features["ECG ischaemia"], "None")

    def test_feature_vector_rejects_conflicting_or_unknown_labels(self):
        with self.assertRaisesRegex(ValueError, "both present and absent"):
            build_model_input(["adp_dlr"], ["ADP_DLR"])
        with self.assertRaisesRegex(ValueError, "Unknown symptom"):
            build_model_input(["not in catalog"])

    def test_rule_matching_prioritizes_red_then_yellow_then_green(self):
        self.assertEqual(
            check_triage_rules(
                ["dehydration", "mild cough"], RULES, symptom_names=TEST_SYMPTOMS
            ),
            "Consultation",
        )
        self.assertEqual(
            check_triage_rules(["mild cough"], RULES, symptom_names=TEST_SYMPTOMS),
            "Self-Care",
        )
        self.assertEqual(
            check_triage_rules(
                ["unresponsiveness", "dehydration"],
                RULES,
                symptom_names=TEST_SYMPTOMS,
            ),
            "Emergency",
        )
        self.assertIsNone(
            check_triage_rules([], RULES, symptom_names=TEST_SYMPTOMS)
        )

    def test_grouped_red_rule_requires_its_minimum_number_of_matches(self):
        self.assertIsNone(
            check_triage_rules(
                ["altered mental status"], RULES, symptom_names=TEST_SYMPTOMS
            )
        )
        self.assertEqual(
            check_triage_rules(
                ["altered mental status", "stiff neck"],
                RULES,
                symptom_names=TEST_SYMPTOMS,
            ),
            "Emergency",
        )

    def test_red_rule_short_circuits_without_calling_model(self):
        def unexpected_model(features):
            raise AssertionError(f"Model should not be called with {len(features)} features.")

        result = evaluate_turn(
            ["unresponsiveness"], [], "fr", unexpected_model, rules=RULES
        )

        self.assertEqual(result.status, "complete")
        self.assertEqual(result.outcome, "Emergency")

    def test_red_rule_still_returns_emergency_without_a_configured_model(self):
        result = evaluate_turn(
            ["unresponsiveness"], [], "fr", None, rules=RULES
        )

        self.assertEqual(result.status, "complete")
        self.assertEqual(result.outcome, "Emergency")

    def test_non_emergency_requires_a_configured_model(self):
        with self.assertRaises(TriageModelUnavailableError):
            evaluate_turn([], [], "fr", None, rules=RULES)

    def test_model_selected_symptom_returns_question_in_requested_language(self):
        seen = []

        def model(features):
            seen.append(dict(features))
            return [
                PathologyPrediction("condition A", 0.5, "consultation", "adp_dlr"),
                PathologyPrediction("condition B", 0.5, "self-care", "adp_dlr"),
            ]

        turn = evaluate_turn([], [], "fr", model, rules={"age_groups": {}})

        self.assertEqual(turn.status, "question")
        self.assertEqual(turn.symptom, "adp_dlr")
        self.assertEqual(turn.question, "Avez-vous des ganglions enflés ou douloureux?")
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]["ECG ischaemia"], "None")

    def test_dict_model_output_is_supported(self):
        def model(_features):
            return [
                {
                    "pathology": "condition A",
                    "probability": 0.5,
                    "severity": "consultation",
                    "symptom": "adp_dlr",
                },
                {
                    "pathology": "condition B",
                    "probability": 0.5,
                    "severity": "self-care",
                    "symptom": "adp_dlr",
                },
            ]

        turn = evaluate_turn([], [], "dz", model, rules={"age_groups": {}})

        self.assertEqual(turn.question, "عندك الغدد منفوخين ولا يوجعوك؟")

    def test_confident_model_decision_finishes_turn(self):
        def model(_features):
            return [
                {
                    "pathology": "condition A",
                    "probability": 0.9,
                    "severity": "consultation",
                    "symptom": None,
                }
            ]

        turn = evaluate_turn([], [], "ar", model, rules={"age_groups": {}})

        self.assertEqual(turn.status, "complete")
        self.assertEqual(turn.outcome, "Consultation")
        self.assertIsNone(turn.question)

    def test_model_recommendation_for_already_answered_symptom_requires_review(self):
        def model(_features):
            return [
                PathologyPrediction("condition A", 0.5, "consultation", "adp_dlr"),
                PathologyPrediction("condition B", 0.5, "self-care", "adp_dlr"),
            ]

        turn = evaluate_turn(
            [], ["adp_dlr"], "ar", model, rules={"age_groups": {}}
        )

        self.assertEqual(turn.status, "needs_review")

    def test_clinician_question_is_not_sent_to_the_patient(self):
        def model(_features):
            return [
                PathologyPrediction("condition A", 0.5, "consultation", "aggressive behaviour"),
                PathologyPrediction("condition B", 0.5, "self-care", "aggressive behaviour"),
            ]

        turn = evaluate_turn([], [], "ar", model, rules={"age_groups": {}})

        self.assertEqual(turn.status, "needs_review")
        self.assertIsNone(turn.question)

    def test_categorical_question_is_not_asked_with_yes_no_controls(self):
        def model(_features):
            return [
                PathologyPrediction("condition A", 0.5, "consultation", "douleurxx_intens"),
                PathologyPrediction("condition B", 0.5, "self-care", "douleurxx_intens"),
            ]

        turn = evaluate_turn([], [], "fr", model, rules={"age_groups": {}})

        self.assertEqual(turn.status, "needs_review")
        self.assertIsNone(turn.question)

    def test_localized_question_rejects_unknown_symptom(self):
        with self.assertRaisesRegex(ValueError, "unknown symptom"):
            get_localized_question("not in catalog", "fr")


if __name__ == "__main__":
    unittest.main()
