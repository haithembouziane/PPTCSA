#!/usr/bin/env python3
"""Aggregate DDXPlus symptom and value frequencies by pathology.

results/symptoms/symptoms.json gives the evidence code of each DDXPlus symptom
key. The script checks that the French question of each key is equal to the
question in release_evidences.json.
Categorical and multi-choice values are rendered with their English labels,
matching the existing DDXPlus summary artifact.
"""

from __future__ import annotations

import argparse
import ast
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_CONDITIONS = DATA_DIR / "release_conditions.json"
DEFAULT_EVIDENCES = DATA_DIR / "release_evidences.json"
DEFAULT_SYMPTOMS = PROJECT_ROOT / "results/symptoms/symptoms.json"
DEFAULT_OUTPUT = PROJECT_ROOT / "results/DDXPlus/DDXPlus_Final_Symptoms.json"
DEFAULT_PATIENT_FILES = [
    DATA_DIR / "release_train_patients/release_train_patients",
    DATA_DIR / "release_validate_patients/release_validate_patients",
    DATA_DIR / "release_test_patients/release_test_patients",
]


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as source_file:
        return json.load(source_file)


def parse_evidences(raw: str) -> dict[str, list[str | None]]:
    """Parse a patient's Python-list-formatted evidence field safely."""
    items = ast.literal_eval(raw)
    if not isinstance(items, (list, tuple)):
        raise ValueError("EVIDENCES must contain a list")

    grouped: dict[str, list[str | None]] = defaultdict(list)
    for item in items:
        if not isinstance(item, str):
            raise ValueError(f"Evidence entries must be strings, got {item!r}")
        if "_@_" in item:
            code, value = item.split("_@_", 1)
            grouped[code].append(value)
        else:
            grouped[item].append(None)
    return grouped


def evidence_code_to_symptom_name(evidences: dict, symptoms: dict) -> dict[str, str]:
    """Map each evidence code to its symptom key, from symptoms.json.

    Only keys with an evidence code (the DDXPlus keys) are used. The French
    question of each key must be equal to the question of its evidence code.
    """
    mapping = {}
    for key, entry in symptoms.items():
        code = entry.get("evidence_code")
        if not code:
            continue
        evidence = evidences.get(code)
        if evidence is None:
            raise KeyError(f"Evidence code {code} of {key!r} is not in the evidence file")
        if entry.get("question_fr") != evidence.get("question_fr"):
            raise ValueError(f"question_fr of {key!r} is different from evidence {code}")
        if code in mapping:
            raise ValueError(f"Evidence code {code} is used by {mapping[code]!r} and {key!r}")
        mapping[code] = key
    return mapping


def build_output(conditions: dict, evidences: dict, code_to_name: dict[str, str]) -> dict:
    name_to_code = {name: code for code, name in code_to_name.items()}
    output = {}

    for condition_name, condition in conditions.items():
        symptoms = {}
        for symptom_name in condition.get("symptoms", {}):
            code = name_to_code.get(symptom_name)
            if code is None:
                raise KeyError(f"No evidence code found for symptom {symptom_name!r}")
            data_type = evidences[code]["data_type"]
            entry = {"type": data_type, "frequency": 0}
            if data_type in {"C", "M"}:
                entry["values"] = {}
            symptoms[symptom_name] = entry

        output[condition_name] = {
            "condition_name": condition_name,
            "cond-name-eng": condition.get("cond-name-eng", ""),
            "icd10-id": condition.get("icd10-id", ""),
            "severity": condition.get("severity"),
            "patient_count": 0,
            "symptoms": symptoms,
        }
    return output


def process_patient_file(
    path: Path,
    output: dict,
    english_to_french: dict[str, str],
    name_to_code: dict[str, str],
    evidences: dict,
    include_defaults: bool = False,
    limit: int | None = None,
) -> int:
    processed = 0
    with path.open(newline="", encoding="utf-8") as patient_file:
        reader = csv.DictReader(patient_file)
        required = {"PATHOLOGY", "EVIDENCES"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"{path} must include columns: {sorted(required)}")

        for row in reader:
            if limit is not None and processed >= limit:
                break
            condition_name = english_to_french.get(row["PATHOLOGY"])
            if condition_name is None:
                raise KeyError(f"Unknown pathology in patient file: {row['PATHOLOGY']!r}")

            condition = output[condition_name]
            condition["patient_count"] += 1
            patient_evidences = parse_evidences(row["EVIDENCES"])

            for symptom_name, entry in condition["symptoms"].items():
                code = name_to_code[symptom_name]
                values = patient_evidences.get(code)
                if values is None:
                    continue

                if entry["type"] in {"C", "M"} and not include_defaults:
                    default_value = str(evidences[code].get("default_value"))
                    values = [value for value in values if value != default_value]
                    if not values:
                        continue

                entry["frequency"] += 1
                if entry["type"] in {"C", "M"}:
                    for value in set(values):
                        entry["values"][value] = entry["values"].get(value, 0) + 1
            processed += 1
    return processed


def value_label(code: str, value: str, evidences: dict) -> str:
    value_meaning = evidences[code].get("value_meaning") or {}
    english_name = (value_meaning.get(value) or {}).get("en")
    if english_name and english_name != value:
        return f"{english_name} ({value})"
    return value


def percentage(part: int, whole: int) -> float:
    return round(100.0 * part / whole, 2) if whole else 0.0


def finalize_output(output: dict, name_to_code: dict[str, str], evidences: dict) -> dict:
    for condition in output.values():
        patient_count = condition["patient_count"]
        for symptom_name, entry in condition["symptoms"].items():
            count = entry["frequency"]
            entry["count"] = count
            entry["frequency"] = percentage(count, patient_count)
            if "values" not in entry:
                continue

            code = name_to_code[symptom_name]
            sorted_values = sorted(entry["values"].items(), key=lambda item: (-item[1], item[0]))
            values_percent = {}
            value_counts = {}
            for raw_value, value_count in sorted_values:
                label = value_label(code, raw_value, evidences)
                values_percent[label] = percentage(value_count, count)
                value_counts[label] = value_count
            entry["values"] = values_percent
            entry["value_counts"] = value_counts
            if entry["type"] == "C":
                entry["value"] = value_label(code, sorted_values[0][0], evidences) if sorted_values else None
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patient_files", nargs="*", type=Path, default=DEFAULT_PATIENT_FILES)
    parser.add_argument("--conditions", type=Path, default=DEFAULT_CONDITIONS)
    parser.add_argument("--evidences", type=Path, default=DEFAULT_EVIDENCES)
    parser.add_argument("--symptoms", type=Path, default=DEFAULT_SYMPTOMS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--limit", type=int, default=None, help="limit rows per input file")
    parser.add_argument(
        "--include-defaults",
        action="store_true",
        help="count categorical/multi-choice defaults (required to reproduce the checked-in artifact)",
    )
    args = parser.parse_args()

    conditions = load_json(args.conditions)
    evidences = load_json(args.evidences)
    code_to_name = evidence_code_to_symptom_name(evidences, load_json(args.symptoms))
    name_to_code = {name: code for code, name in code_to_name.items()}
    english_to_french = {
        condition["cond-name-eng"]: condition_name
        for condition_name, condition in conditions.items()
        if condition.get("cond-name-eng")
    }
    output = build_output(conditions, evidences, code_to_name)

    total = 0
    for path in args.patient_files:
        if not path.exists():
            raise FileNotFoundError(f"Patient file not found: {path}")
        processed = process_patient_file(
            path, output, english_to_french, name_to_code, evidences,
            include_defaults=args.include_defaults, limit=args.limit,
        )
        total += processed
        print(f"Processed {processed:,} patients from {path}")

    finalize_output(output, name_to_code, evidences)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as output_file:
        json.dump(output, output_file, ensure_ascii=False, indent=2)
        output_file.write("\n")
    print(f"Processed {total:,} patients; wrote {len(output)} conditions to {args.output}")


if __name__ == "__main__":
    main()
