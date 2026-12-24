"""Adapt the bundled DDXPlus triage model to the app's symptom contract."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from naive_bayes_model.code.triage import TriageModel as DDXPlusTriageModel
from knowledge.symptoms import load_symptom_catalog
from orchestrator import FeatureValue, PathologyPrediction


MODEL_SEVERITIES = {
    1: "emergency",
    2: "consultation",
    3: "self-care",
}
APP_LANGUAGES = ("ar", "fr", "dz_ar")


class DDXPlusTriageAdapter:
    def __init__(self, model: DDXPlusTriageModel | None = None):
        self.model = model if model is not None else DDXPlusTriageModel.load()
        catalog = load_symptom_catalog()
        self.askable_features = {
            key
            for key, spec in self.model.features.items()
            if key in catalog
            and spec.get("data_type") == "binary"
            and catalog[key].get("asked_to") in {"patient", "companion"}
            and catalog[key].get("type") in {None, "B"}
            and all(
                isinstance(catalog[key].get("question", {}).get(language), str)
                and catalog[key]["question"][language].strip()
                for language in APP_LANGUAGES
            )
        }

    def __call__(
        self, features: Mapping[str, FeatureValue]
    ) -> Sequence[PathologyPrediction]:
        values = {"1": 1, "0": 0, "None": None}
        model_input = {
            key: values[value]
            for key, value in features.items()
            if key in self.model.features
            and self.model.features[key].get("data_type") == "binary"
        }
        unsupported_questions = set(self.model.features) - self.askable_features
        result = self.model.predict_detailed(
            model_input,
            asked=unsupported_questions,
        )
        next_question = result["next_symptom"]
        next_symptom = next_question["key"] if next_question is not None else None
        rows = [result, *result["alternatives"]]
        predictions = []
        for row in rows:
            severity = MODEL_SEVERITIES.get(row["severity"])
            if severity is None:
                raise ValueError(f"Unsupported DDXPlus severity: {row['severity']!r}")
            predictions.append(
                PathologyPrediction(
                    name=row["pathology"],
                    probability=row["probability"],
                    severity=severity,
                    symptom=next_symptom,
                )
            )

        probability_total = sum(prediction.probability for prediction in predictions)
        if probability_total > 1:
            predictions = [
                PathologyPrediction(
                    name=prediction.name,
                    probability=prediction.probability / probability_total,
                    severity=prediction.severity,
                    symptom=prediction.symptom,
                )
                for prediction in predictions
            ]
        return predictions
