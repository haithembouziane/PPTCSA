"""Shared access and consistency checks for the canonical symptom catalog."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path


SYMPTOM_CATALOG_PATH = Path(__file__).resolve().parents[1] / "symptom_questions.json"


def load_symptom_catalog(
    path: Path = SYMPTOM_CATALOG_PATH,
) -> dict[str, object]:
    try:
        catalog = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"Cannot read symptom catalog {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Symptom catalog is not valid JSON: {exc}") from exc

    symptoms = catalog.get("symptoms") if isinstance(catalog, dict) else None
    if not isinstance(symptoms, dict) or not symptoms:
        raise ValueError(f"Symptom catalog {path} has no symptoms object.")
    return symptoms


def load_symptoms(path: Path = SYMPTOM_CATALOG_PATH) -> tuple[str, ...]:
    return tuple(load_symptom_catalog(path))


def validate_rule_symptoms(
    rules: Mapping[str, object],
    catalog_path: Path = SYMPTOM_CATALOG_PATH,
) -> None:
    known_symptoms = set(load_symptom_catalog(catalog_path))
    missing: set[str] = set()

    def collect(value: object) -> None:
        if isinstance(value, Mapping):
            labels = value.get("symptoms")
            if isinstance(labels, list):
                missing.update(
                    label
                    for label in labels
                    if isinstance(label, str) and label not in known_symptoms
                )
            for child in value.values():
                collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)

    collect(rules)
    if missing:
        labels = ", ".join(sorted(missing, key=str.casefold))
        raise ValueError(f"Triage rule symptom labels missing from the catalog: {labels}")
