#!/usr/bin/env python3
"""E01: build one patient question per symptom key in 5 languages.

Inputs:
  results/symptoms/symptoms.json                             keys, types, evidence codes, en/fr questions
  data/release_evidences.json                                DDXPlus questions (check of question_fr)
  results/WHO/WHO_data.json                                  WHO criteria for the WHO keys
  experiments/E01_symptom_questions/questions_source.yaml    curated translations

Outputs:
  results/questions/symptom_questions.json
  results/questions/symptom_questions_report.md

The build is deterministic. The same inputs give the same output bytes.
The script stops with exit code 1 if it finds an error. Warnings do not stop it.

Usage:
  python3 experiments/E01_symptom_questions/build_questions.py
  python3 experiments/E01_symptom_questions/build_questions.py --check
  python3 experiments/E01_symptom_questions/build_questions.py --output /tmp/e01
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

EXPERIMENT_ID = "E01_symptom_questions"
EXPERIMENT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = EXPERIMENT_DIR.parents[1]

SYMPTOMS = PROJECT_ROOT / "results/symptoms/symptoms.json"
EVIDENCES = PROJECT_ROOT / "data/release_evidences.json"
WHO_DATA = PROJECT_ROOT / "results/WHO/WHO_data.json"
SOURCE = EXPERIMENT_DIR / "questions_source.yaml"
OUTPUT_DIR = PROJECT_ROOT / "results/questions"
OUTPUT_JSON = "symptom_questions.json"
OUTPUT_REPORT = "symptom_questions_report.md"

LANGS = ("en", "fr", "ar", "dz_ar", "dz_lat")
TRANSLATED_LANGS = ("ar", "dz_ar", "dz_lat")
ORIGINS = ("ddxplus", "generated")
ASKED_TO = ("patient", "companion", "clinician")
SOURCE_FIELDS = {"origin", "asked_to", *LANGS}

ARABIC_LETTER = re.compile(r"[ء-ي]")
QUESTION_END = ("?", "؟", ":")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def load_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: top level must be a mapping")
    return data


def collect_who_criteria(who_data: dict) -> dict[str, list[dict]]:
    """Map each WHO symptom name to the WHO criteria (questions) that use it."""
    found: dict[str, list[dict]] = defaultdict(list)

    def walk(node, path: tuple[str, ...]) -> None:
        if isinstance(node, dict):
            if "symptoms" in node and "question" in node:
                age_group = path[1] if len(path) > 1 and path[0] == "age_groups" else None
                level = path[2] if len(path) > 2 else None
                for name in node["symptoms"]:
                    item = {"age_group": age_group, "level": level, "question": node["question"]}
                    if item not in found[name]:
                        found[name].append(item)
            for key, value in node.items():
                walk(value, path + (key,))
        elif isinstance(node, list):
            for value in node:
                walk(value, path)

    walk(who_data.get("age_groups", {}), ("age_groups",))
    return dict(found)


def build(symptoms: dict, evidences: dict, who_criteria: dict, source: dict):
    """Return (entries, errors, warnings). The order of entries is the order of symptoms.json."""
    errors: list[str] = []
    warnings: list[str] = []
    entries: dict[str, dict] = {}

    for key in sorted(set(source) - set(symptoms)):
        errors.append(f"{key}: key is in the source YAML but not in symptoms.json")

    for key, symptom in symptoms.items():
        src = source.get(key)
        if not isinstance(src, dict):
            errors.append(f"{key}: key is missing from the source YAML")
            continue

        unknown = set(src) - SOURCE_FIELDS
        if unknown:
            errors.append(f"{key}: unknown field(s) {sorted(unknown)}")

        code = symptom.get("evidence_code")
        expected_origin = "ddxplus" if code else "generated"
        origin = src.get("origin")
        if origin != expected_origin:
            errors.append(f"{key}: origin is {origin!r}, expected {expected_origin!r}")
            continue

        asked_to = src.get("asked_to", "patient")
        if asked_to not in ASKED_TO:
            errors.append(f"{key}: asked_to is {asked_to!r}, expected one of {ASKED_TO}")

        question: dict[str, str | None] = {}
        if origin == "ddxplus":
            for lang in ("en", "fr"):
                if lang in src:
                    errors.append(f"{key}: do not write {lang} for a ddxplus key")
            evidence = evidences.get(code)
            if evidence is None:
                errors.append(f"{key}: evidence code {code} is not in release_evidences.json")
            elif evidence.get("question_fr") != symptom.get("question_fr"):
                errors.append(f"{key}: question_fr is different from release_evidences.json[{code}]")
            question["en"] = symptom.get("question_en")
            question["fr"] = symptom.get("question_fr")
        else:
            question["en"] = src.get("en")
            question["fr"] = src.get("fr")
        for lang in TRANSLATED_LANGS:
            question[lang] = src.get(lang)

        for lang in LANGS:
            text = question[lang]
            if not isinstance(text, str) or not text.strip():
                errors.append(f"{key}: {lang} question is empty")
                continue
            question[lang] = text = text.strip()
            if not text.endswith(QUESTION_END):
                warnings.append(f"{key}: {lang} question does not end with ? or ؟")
            has_arabic = bool(ARABIC_LETTER.search(text))
            if lang in ("ar", "dz_ar") and not has_arabic:
                warnings.append(f"{key}: {lang} question has no Arabic letters")
            if lang in ("en", "fr", "dz_lat") and has_arabic:
                warnings.append(f"{key}: {lang} question contains Arabic letters")

        status = {lang: ("source" if origin == "ddxplus" and lang in ("en", "fr") else "draft")
                  for lang in LANGS}
        entry = {
            "evidence_code": code,
            "type": symptom.get("type"),
            "source": "DDXPlus" if origin == "ddxplus" else symptom.get("source", "WHO"),
            "origin": origin,
            "asked_to": asked_to,
            "status": status,
            "question": {lang: question[lang] for lang in LANGS},
        }
        if symptom.get("question_en_dataset"):
            entry["question_en_dataset"] = symptom["question_en_dataset"]
        if origin == "generated":
            criteria = who_criteria.get(key, [])
            if not criteria:
                warnings.append(f"{key}: no WHO criterion in WHO_data.json")
            entry["who_criteria"] = criteria
        entries[key] = entry

    for lang in LANGS:
        seen: dict[str, list[str]] = defaultdict(list)
        for key, entry in entries.items():
            text = entry["question"][lang]
            if isinstance(text, str):
                seen[text].append(key)
        for text, keys in sorted(seen.items()):
            if len(keys) > 1:
                warnings.append(f"same {lang} question for {keys}: {text}")

    return entries, errors, warnings


def render_json(entries: dict) -> str:
    document = {
        "experiment": EXPERIMENT_ID,
        "languages": list(LANGS),
        "count": len(entries),
        "symptoms": entries,
    }
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def render_report(entries: dict, errors: list[str], warnings: list[str],
                  inputs: dict[str, Path]) -> str:
    origins = Counter(entry["origin"] for entry in entries.values())
    asked = Counter(entry["asked_to"] for entry in entries.values())
    lines = [
        f"# {EXPERIMENT_ID} report",
        "",
        "## Inputs",
        "",
        "| File | SHA-256 |",
        "|---|---|",
    ]
    for path in inputs.values():
        lines.append(f"| `{path.relative_to(PROJECT_ROOT).as_posix()}` | `{sha256(path)}` |")
    lines += [
        "",
        "## Counts",
        "",
        f"- Keys: {len(entries)}",
        *[f"- Origin `{name}`: {origins.get(name, 0)}" for name in ORIGINS],
        *[f"- Asked to `{name}`: {asked.get(name, 0)}" for name in ASKED_TO],
        "",
        "| Language | Questions | Source | Draft |",
        "|---|---|---|---|",
    ]
    for lang in LANGS:
        filled = sum(1 for e in entries.values() if e["question"][lang])
        source = sum(1 for e in entries.values() if e["status"][lang] == "source")
        lines.append(f"| {lang} | {filled} | {source} | {filled - source} |")
    lines += ["", f"## Errors ({len(errors)})", ""]
    lines += [f"- {item}" for item in errors] or ["None."]
    lines += ["", f"## Warnings ({len(warnings)})", ""]
    lines += [f"- {item}" for item in warnings] or ["None."]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="validate only, write nothing")
    parser.add_argument("--output", type=Path, default=OUTPUT_DIR, help="output folder")
    parser.add_argument("--source", type=Path, default=SOURCE, help="source YAML")
    args = parser.parse_args(argv)

    inputs = {"symptoms": SYMPTOMS, "evidences": EVIDENCES, "who": WHO_DATA, "source": args.source}
    entries, errors, warnings = build(
        load_json(SYMPTOMS), load_json(EVIDENCES),
        collect_who_criteria(load_json(WHO_DATA)), load_yaml(args.source),
    )

    origins = Counter(entry["origin"] for entry in entries.values())
    print(f"{len(entries)} keys ({origins.get('ddxplus', 0)} ddxplus, "
          f"{origins.get('generated', 0)} generated), "
          f"{len(errors)} errors, {len(warnings)} warnings")
    for item in errors:
        print(f"ERROR: {item}", file=sys.stderr)

    if not args.check:
        args.output.mkdir(parents=True, exist_ok=True)
        if not errors:
            (args.output / OUTPUT_JSON).write_text(render_json(entries), encoding="utf-8")
        (args.output / OUTPUT_REPORT).write_text(
            render_report(entries, errors, warnings, inputs), encoding="utf-8")
        print(f"Wrote {args.output}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
