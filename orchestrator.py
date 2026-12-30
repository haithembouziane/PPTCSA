"""Symptom-rule checks and an injectable model-driven symptom question loop."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from chatbot import load_rules
from knowledge.symptoms import load_symptom_catalog, load_symptoms


Decision = Literal["Emergency", "Consultation", "Self-Care"]
FeatureValue = Literal["0", "1", "None"]
Language = Literal["ar", "dz", "fr"]
QUESTION_LANGUAGE_KEYS: dict[Language, str] = {
    "ar": "ar",
    "dz": "dz_ar",
    "fr": "fr",
}
DEFAULT_SEVERITY_DECISIONS: dict[str, Decision] = {
    "emergency": "Emergency",
    "red": "Emergency",
    "consultation": "Consultation",
    "yellow": "Consultation",
    "self-care": "Self-Care",
    "self_care": "Self-Care",
    "green": "Self-Care",
}


@dataclass(frozen=True)
class PathologyPrediction:
    name: str
    probability: float
    severity: str
    symptom: str | None


class TriageModel(Protocol):
    def __call__(
        self, features: Mapping[str, FeatureValue], /
    ) -> Sequence[PathologyPrediction | Mapping[str, object]]: ...


class TriageModelUnavailableError(RuntimeError):
    """Raised when a non-emergency assessment needs an unavailable model."""


def get_localized_question(symptom: str, language: Language) -> str:
    catalog = load_symptom_catalog()
    canonical = {label.casefold(): label for label in catalog}
    label = canonical.get(symptom.strip().casefold())
    if label is None:
        raise ValueError(f"Model requested an unknown symptom: {symptom!r}")
    entry = catalog[label]
    if not isinstance(entry, dict):
        raise ValueError(f"Question catalog entry for {label!r} is invalid.")
    if entry.get("asked_to") not in {"patient", "companion"}:
        raise ValueError(f"Question for {label!r} is not intended for a patient or companion.")
    if entry.get("type") not in {None, "B"}:
        raise ValueError(f"Question for {label!r} requires a non-binary answer.")
    questions = entry.get("question")
    language_key = QUESTION_LANGUAGE_KEYS[language]
    if not isinstance(questions, dict):
        raise ValueError(f"Question catalog entry for {label!r} has no questions.")
    question = questions.get(language_key)
    if not isinstance(question, str) or not question.strip():
        raise ValueError(f"No {language_key} question is available for {label!r}.")
    return question


def _normalize_symptoms(
    values: Iterable[str], symptom_names: Sequence[str]
) -> set[str]:
    if isinstance(values, str):
        raise ValueError("Symptoms must be an iterable of labels, not one string.")
    canonical = {name.casefold(): name for name in symptom_names}
    normalized: set[str] = set()
    for value in values:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Every symptom must be a non-empty string.")
        name = canonical.get(value.strip().casefold())
        if name is None:
            raise ValueError(f"Unknown symptom label: {value!r}")
        normalized.add(name)
    return normalized


def build_model_input(
    present: Iterable[str],
    absent: Iterable[str] = (),
    symptom_names: Sequence[str] | None = None,
) -> dict[str, FeatureValue]:
    """Build the complete binary feature vector; unreported symptoms remain unknown."""
    names = tuple(symptom_names) if symptom_names is not None else load_symptoms()
    present_names = _normalize_symptoms(present, names)
    absent_names = _normalize_symptoms(absent, names)
    overlap = present_names & absent_names
    if overlap:
        raise ValueError(f"Symptoms cannot be both present and absent: {sorted(overlap)}")
    return {
        symptom: "1" if symptom in present_names else "0" if symptom in absent_names else "None"
        for symptom in names
    }


def _item_matches(item: object, present: set[str]) -> bool:
    if not isinstance(item, Mapping):
        return False
    labels = item.get("symptoms", [])
    present_folded = {symptom.casefold() for symptom in present}
    return isinstance(labels, list) and any(
        isinstance(label, str) and label.casefold() in present_folded
        for label in labels
    )


def _section_matches(section: object, present: set[str]) -> bool:
    if not isinstance(section, Mapping):
        return False
    for key in ("questions", "automatic_cases", "rules"):
        items = section.get(key, [])
        if isinstance(items, list) and any(_item_matches(item, present) for item in items):
            return True

    groups = section.get("any_two_groups", [])
    if isinstance(groups, list):
        for group in groups:
            if not isinstance(group, Mapping):
                continue
            items = group.get("questions", [])
            minimum_yes = group.get("minimum_yes")
            if (
                isinstance(items, list)
                and isinstance(minimum_yes, int)
                and sum(_item_matches(item, present) for item in items) >= minimum_yes
            ):
                return True
    return False


def check_triage_rules(
    symptoms: Iterable[str],
    rules: Mapping[str, object] | None = None,
    symptom_names: Sequence[str] | None = None,
) -> Decision | None:
    """Return the highest matching rule outcome, or None when no rule matches."""
    names = tuple(symptom_names) if symptom_names is not None else load_symptoms()
    present = _normalize_symptoms(symptoms, names)
    if rules is None:
        rules = load_rules()
    age_groups = rules.get("age_groups")
    if not isinstance(age_groups, Mapping):
        raise ValueError("Triage rules need an age_groups object.")

    outcome_order: tuple[tuple[str, Decision], ...] = (
        ("red", "Emergency"),
        ("yellow", "Consultation"),
        ("green", "Self-Care"),
    )
    for outcome, label in outcome_order:
        if any(
            isinstance(population, Mapping) and _section_matches(population.get(outcome), present)
            for population in age_groups.values()
        ):
            return label
    return None


def _validated_predictions(
    predictions: Sequence[PathologyPrediction | Mapping[str, object]],
) -> tuple[PathologyPrediction, ...]:
    if not predictions:
        raise ValueError("The model returned no pathology predictions.")
    names: set[str] = set()
    total = 0.0
    validated: list[PathologyPrediction] = []
    for raw_prediction in predictions:
        if isinstance(raw_prediction, PathologyPrediction):
            prediction = raw_prediction
        elif isinstance(raw_prediction, Mapping):
            if "symptom" not in raw_prediction:
                raise ValueError("Each model prediction needs a symptom field.")
            name = raw_prediction.get("pathology")
            probability = raw_prediction.get("probability")
            severity = raw_prediction.get("severity")
            symptom = raw_prediction.get("symptom")
            if not isinstance(name, str):
                raise ValueError("Each model prediction needs a pathology string.")
            if not isinstance(probability, (int, float)) or isinstance(probability, bool):
                raise ValueError(f"Invalid probability for pathology {name!r}.")
            if not isinstance(severity, str):
                raise ValueError(f"Pathology {name!r} needs a severity label.")
            if symptom is not None and not isinstance(symptom, str):
                raise ValueError(f"Pathology {name!r} has an invalid next symptom.")
            prediction = PathologyPrediction(
                name=name,
                probability=float(probability),
                severity=severity,
                symptom=symptom,
            )
        else:
            raise TypeError("Model outputs must be prediction objects or dictionaries.")
        if not isinstance(prediction.name, str) or not prediction.name.strip() or prediction.name in names:
            raise ValueError("Model pathology names must be non-empty and unique.")
        if (
            isinstance(prediction.probability, bool)
            or not isinstance(prediction.probability, (int, float))
            or not math.isfinite(prediction.probability)
            or not 0 <= prediction.probability <= 1
        ):
            raise ValueError(f"Invalid probability for pathology {prediction.name!r}.")
        if not isinstance(prediction.severity, str) or not prediction.severity.strip():
            raise ValueError(f"Pathology {prediction.name!r} needs a severity label.")
        if prediction.symptom is not None and (
            not isinstance(prediction.symptom, str) or not prediction.symptom.strip()
        ):
            raise ValueError(f"Pathology {prediction.name!r} has an invalid next symptom.")
        names.add(prediction.name)
        total += prediction.probability
        validated.append(
            PathologyPrediction(
                name=prediction.name,
                probability=float(prediction.probability),
                severity=prediction.severity,
                symptom=prediction.symptom,
            )
        )
    if total <= 0 or total > 1.000001:
        raise ValueError("Model probabilities must sum to a value in (0, 1].")
    return tuple(validated)


def _severity_decision(
    severity: str, severity_decisions: Mapping[str, Decision]
) -> Decision:
    key = severity.strip().casefold()
    try:
        return severity_decisions[key]
    except KeyError as exc:
        raise ValueError(
            f"Unsupported severity {severity!r}; provide an explicit severity_decisions mapping."
        ) from exc


def _confident_decision(
    predictions: Sequence[PathologyPrediction],
    threshold: float,
    severity_decisions: Mapping[str, Decision],
) -> Decision | None:
    totals: dict[Decision, float] = {
        "Emergency": 0.0,
        "Consultation": 0.0,
        "Self-Care": 0.0,
    }
    for prediction in predictions:
        decision = _severity_decision(prediction.severity, severity_decisions)
        totals[decision] += prediction.probability
    most_severe_first: tuple[Decision, ...] = ("Emergency", "Consultation", "Self-Care")
    decision = max(most_severe_first, key=totals.__getitem__)
    return decision if totals[decision] >= threshold else None


def _most_urgent(first: Decision | None, second: Decision | None) -> Decision | None:
    priority: dict[Decision, int] = {
        "Emergency": 0,
        "Consultation": 1,
        "Self-Care": 2,
    }
    if first is None:
        return second
    if second is None:
        return first
    return first if priority[first] <= priority[second] else second


@dataclass(frozen=True)
class TriageTurn:
    status: Literal["question", "complete", "needs_review"]
    question: str | None = None
    symptom: str | None = None
    outcome: Decision | None = None


def evaluate_turn(
    present_symptoms: Iterable[str],
    absent_symptoms: Iterable[str],
    language: Language,
    model: TriageModel | None,
    *,
    rules: Mapping[str, object] | None = None,
    confidence_threshold: float = 0.8,
    severity_decisions: Mapping[str, Decision] | None = None,
) -> TriageTurn:
    """Evaluate one turn and return either an orientation or the model's next question."""
    if not 0 < confidence_threshold <= 1:
        raise ValueError("confidence_threshold must be greater than 0 and at most 1.")
    if language not in QUESTION_LANGUAGE_KEYS:
        raise ValueError(f"Unsupported language: {language!r}")

    symptom_names = load_symptoms()
    present = _normalize_symptoms(present_symptoms, symptom_names)
    absent = _normalize_symptoms(absent_symptoms, symptom_names)
    if present & absent:
        raise ValueError(f"Symptoms cannot be both present and absent: {sorted(present & absent)}")

    if rules is None:
        rules = load_rules()
    rule_decision = check_triage_rules(present, rules, symptom_names)
    if rule_decision == "Emergency":
        return TriageTurn(status="complete", outcome="Emergency")

    if model is None:
        raise TriageModelUnavailableError(
            "The probabilistic triage model is not configured."
        )

    features = build_model_input(present, absent, symptom_names)
    predictions = _validated_predictions(model(features))
    decisions = (
        severity_decisions
        if severity_decisions is not None
        else DEFAULT_SEVERITY_DECISIONS
    )
    model_decision = _confident_decision(predictions, confidence_threshold, decisions)
    if model_decision is not None:
        outcome = _most_urgent(rule_decision, model_decision)
        return TriageTurn(status="complete", outcome=outcome)

    next_prediction = max(predictions, key=lambda prediction: prediction.probability)
    next_symptom = next_prediction.symptom
    if next_symptom is None:
        return TriageTurn(status="needs_review", outcome=rule_decision)
    canonical = {name.casefold(): name for name in symptom_names}
    next_symptom = canonical.get(next_symptom.strip().casefold())
    if next_symptom is None:
        raise ValueError(f"Model requested an unknown symptom: {next_prediction.symptom!r}")
    if next_symptom in present or next_symptom in absent:
        return TriageTurn(status="needs_review", outcome=rule_decision)
    entry = load_symptom_catalog()[next_symptom]
    if (
        not isinstance(entry, dict)
        or entry.get("asked_to") not in {"patient", "companion"}
        or entry.get("type") not in {None, "B"}
    ):
        return TriageTurn(status="needs_review", outcome=rule_decision)
    return TriageTurn(
        status="question",
        symptom=next_symptom,
        question=get_localized_question(next_symptom, language),
        outcome=rule_decision,
    )


def orchestrate(
    symptoms: Iterable[str],
    model: TriageModel,
    ask_symptom: Callable[[str], str],
    *,
    absent_symptoms: Iterable[str] = (),
    rules: Mapping[str, object] | None = None,
    confidence_threshold: float = 0.8,
    severity_decisions: Mapping[str, Decision] | None = None,
) -> Decision | None:
    """Run turns interactively, asking the localized question selected by the model."""
    present = set(symptoms)
    absent = set(absent_symptoms)
    while True:
        turn = evaluate_turn(
            present,
            absent,
            "ar",
            model,
            rules=rules,
            confidence_threshold=confidence_threshold,
            severity_decisions=severity_decisions,
        )
        if turn.status == "complete":
            return turn.outcome
        if turn.status == "needs_review" or turn.symptom is None or turn.question is None:
            return turn.outcome

        answer = ask_symptom(turn.question).strip().casefold()
        if answer not in {"yes", "no"}:
            raise ValueError(f"Answer for {turn.symptom!r} must be 'yes' or 'no'.")
        if answer == "yes":
            present.add(turn.symptom)
        else:
            absent.add(turn.symptom)
