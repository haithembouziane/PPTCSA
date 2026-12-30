import json
from pathlib import Path
from typing import Iterable


GUIDANCE_PATH = Path(__file__).with_name("self_care_guidance.json")
LANGUAGE_FIELDS = {"ar": "ar", "dz": "dz_ar", "fr": "fr"}


def select_self_care_guidance(
    symptoms: Iterable[str],
    language: str,
) -> list[dict[str, object]]:
    language_field = LANGUAGE_FIELDS[language]
    symptom_set = {symptom.casefold() for symptom in symptoms}
    data = json.loads(GUIDANCE_PATH.read_text(encoding="utf-8"))
    sources = {source["id"]: source for source in data["source_documents"]}
    selected = []

    for rule in data["rules"]:
        matches = {symptom.casefold() for symptom in rule["symptoms_any"]}
        excluded = {
            symptom.casefold() for symptom in rule.get("exclude_if_any", [])
        }
        if not symptom_set.intersection(matches) or symptom_set.intersection(excluded):
            continue

        localized = rule["localized"][language_field]
        selected.append(
            {
                "id": rule["id"],
                "title": localized["title"],
                "advice": localized["advice"],
                "seek_help": localized["seek_help"],
                "sources": [sources[source_id] for source_id in rule["source_ids"]],
            }
        )

    return selected
