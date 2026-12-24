"""CLI runner for WHO IITT age-specific academic triage rules."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Callable, TextIO

from knowledge.symptoms import validate_rule_symptoms


RULES_PATH = Path(__file__).parent / "knowledge" / "triage_rules.json"
VALID_ANSWERS = {"yes", "no", "unsure"}
VALID_AGE_CASES = {"under_8_days", "under_2_months", "under_2_years", "over_70_years", "8_days_to_6_months"}
VALID_AGE_BANDS = {"under_1", "1_to_4", "5_to_11"}


class RulesError(ValueError):
    """Raised when the rules file is malformed or internally inconsistent."""


def load_rules(path: Path = RULES_PATH) -> dict[str, Any]:
    try:
        rules = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise RulesError(f"Cannot read rules file {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise RulesError(f"Rules file is not valid JSON: {exc}") from exc

    if not isinstance(rules, dict) or rules.get("schema_version") != "2.0":
        raise RulesError("Rules file must be an object with schema_version '2.0'.")
    validate_rules(rules)
    return rules


def validate_rules(rules: dict[str, Any]) -> None:
    sources = rules.get("source_documents")
    age_groups = rules.get("age_groups")
    if not isinstance(sources, list) or not sources or not isinstance(age_groups, dict):
        raise RulesError("Rules need source_documents and age_groups.")
    if set(age_groups) != {"adult_12_plus", "child_under_12"}:
        raise RulesError("Rules must define adult_12_plus and child_under_12.")

    source_ids: set[str] = set()
    for source in sources:
        if not isinstance(source, dict) or not isinstance(source.get("id"), str) or not source["id"]:
            raise RulesError("Every source must have a non-empty id.")
        if source["id"] in source_ids:
            raise RulesError(f"Duplicate source id {source['id']!r}.")
        source_ids.add(source["id"])
        if not source.get("url") or not source.get("locator"):
            raise RulesError(f"Source {source['id']!r} needs a URL and locator.")

    def check_symptoms(item: dict[str, Any], section_name: str) -> None:
        symptoms = item.get("symptoms")
        if not isinstance(symptoms, list) or not symptoms or any(
            not isinstance(symptom, str)
            or not symptom.strip()
            or len(symptom.split()) > 3
            or any(word.casefold() in {"and", "or"} for word in symptom.split())
            for symptom in symptoms
        ):
            raise RulesError(f"{section_name} needs one or more symptom labels of at most three words.")

    def check_questions(questions: Any, section_name: str) -> None:
        if not isinstance(questions, list):
            raise RulesError(f"{section_name} must be a list.")
        for question in questions:
            if not isinstance(question, dict):
                raise RulesError(f"Every {section_name} entry must be an object.")
            check_symptoms(question, section_name)
            if not isinstance(question.get("question"), str) or not question["question"]:
                raise RulesError(f"{section_name} entry needs question text.")
            refs = question.get("source_ids")
            if not isinstance(refs, list) or not refs or any(ref not in source_ids for ref in refs):
                raise RulesError(f"{section_name} entry needs valid source_ids.")
            age_case = (
                question.get("age_case")
                or question.get("automatic_age_case")
                or question.get("applies_if", {}).get("age_case")
            )
            if age_case is not None and age_case not in VALID_AGE_CASES:
                raise RulesError(f"{section_name} entry has an unknown age case.")
            age_band = question.get("age_band")
            if age_band is not None and age_band not in VALID_AGE_BANDS:
                raise RulesError(f"{section_name} entry has an unknown age band.")

    for group_id, population in age_groups.items():
        if not isinstance(population, dict):
            raise RulesError(f"Age group {group_id!r} must be an object.")
        for section in ("red", "yellow"):
            section_data = population.get(section)
            if not isinstance(section_data, dict) or not section_data.get("destination"):
                raise RulesError(f"{group_id}.{section} needs a destination and questions.")
            check_questions(section_data.get("questions"), f"{group_id}.{section}.questions")
            if section == "red":
                groups = section_data.get("any_two_groups", [])
                if not isinstance(groups, list):
                    raise RulesError(f"{group_id}.red.any_two_groups must be a list.")
                for group in groups:
                    if not isinstance(group, dict) or not isinstance(group.get("minimum_yes"), int):
                        raise RulesError(f"{group_id}.red has an invalid grouped criterion.")
                    check_questions(group.get("questions"), f"{group_id}.red.any_two_groups")
                    if not 1 <= group["minimum_yes"] <= len(group["questions"]):
                        raise RulesError(f"{group_id}.red has an impossible grouped threshold.")
                check_questions(section_data.get("pregnancy_questions"), f"{group_id}.red.pregnancy_questions")
            if section == "yellow":
                auto_cases = section_data.get("automatic_cases", [])
                if not isinstance(auto_cases, list):
                    raise RulesError(f"{group_id}.yellow.automatic_cases must be a list.")
                for case in auto_cases:
                    if not isinstance(case, dict):
                        raise RulesError(f"{group_id}.yellow has an invalid automatic case.")
                    check_symptoms(case, f"{group_id}.yellow.automatic_cases")
                    if case.get("age_case") not in VALID_AGE_CASES and case.get("condition") != "pregnant_no_red":
                        raise RulesError(f"{group_id}.yellow has an invalid automatic case condition.")
                    refs = case.get("source_ids")
                    if not isinstance(refs, list) or not refs or any(ref not in source_ids for ref in refs):
                        raise RulesError(f"{group_id}.yellow automatic case needs valid source_ids.")
        check_questions(population.get("high_risk_vitals"), f"{group_id}.high_risk_vitals")

    try:
        validate_rule_symptoms(rules)
    except ValueError as exc:
        raise RulesError(str(exc)) from exc


def parse_age(raw: str) -> tuple[str, int]:
    value = raw.strip().casefold()
    if value.isdecimal():
        amount = int(value)
        if amount < 1:
            raise ValueError("Use months or days for age under one year.")
        return "y", amount
    match = re.fullmatch(r"(\d+)\s*(y|m|d)", value)
    if not match:
        raise ValueError("Use whole years, months, or days, such as 12y, 4y, 5m, or 7d.")
    amount, unit = int(match.group(1)), match.group(2)
    if unit == "y" and amount < 1:
        raise ValueError("For age under one year, enter months or days.")
    if unit == "m" and not 1 <= amount <= 11:
        raise ValueError("Enter 1–11 completed months; use years for 12 months or more.")
    if unit == "d" and not 0 <= amount <= 30:
        raise ValueError("Enter 0–30 completed days; use months from one month onward.")
    return unit, amount


def age_group(age: tuple[str, int]) -> str:
    unit, amount = age
    return "adult_12_plus" if unit == "y" and amount >= 12 else "child_under_12"


def age_band(age: tuple[str, int]) -> str:
    unit, amount = age
    if unit in {"m", "d"}:
        return "under_1"
    if 1 <= amount <= 4:
        return "1_to_4"
    return "5_to_11"


def age_case_matches(case_id: str, age: tuple[str, int]) -> bool:
    unit, amount = age
    if case_id == "under_8_days":
        return unit == "d" and amount < 8
    if case_id == "under_2_months":
        return unit == "d" or (unit == "m" and amount < 2)
    if case_id == "under_2_years":
        return unit in {"d", "m"} or (unit == "y" and amount < 2)
    if case_id == "over_70_years":
        return unit == "y" and amount > 70
    if case_id == "8_days_to_6_months":
        return (unit == "d" and amount >= 8) or (unit == "m" and amount <= 6)
    return False


def question_applies(question: dict[str, Any], age: tuple[str, int], pregnancy: str) -> bool:
    conditions = question.get("applies_if", {})
    if "age_case" in conditions and not age_case_matches(conditions["age_case"], age):
        return False
    if "age_years_gt" in conditions:
        unit, amount = age
        if unit != "y" or amount <= conditions["age_years_gt"]:
            return False
    if "pregnancy" in conditions and pregnancy != conditions["pregnancy"]:
        return False
    if question.get("age_band") and question["age_band"] != age_band(age):
        return False
    return True


def _ask_choice(input_fn: Callable[[str], str], prompt: str) -> str:
    retry = False
    while True:
        prefix = "Please answer yes, no, or unsure. " if retry else ""
        answer = input_fn(f"{prefix}{prompt} (yes / no / unsure): ").strip().casefold()
        if answer in VALID_ANSWERS:
            return answer
        retry = True


def _ask_age(input_fn: Callable[[str], str]) -> tuple[str, int]:
    retry = False
    while True:
        prefix = "Enter an age such as 12y, 4y, 5m, or 7d. " if retry else ""
        raw = input_fn(f"{prefix}Fictional case age: ")
        try:
            return parse_age(raw)
        except ValueError:
            retry = True


def _sources(criteria: list[dict[str, Any]]) -> list[str]:
    return list(dict.fromkeys(source for item in criteria for source in item.get("source_ids", [])))


def _result(
    output: TextIO,
    result: str,
    destination: str,
    criteria: list[dict[str, Any]] | None = None,
    source_ids: list[str] | None = None,
) -> None:
    print(f"\nResult: {result.upper()}", file=output)
    print(destination, file=output)
    if criteria:
        symptoms = dict.fromkeys(symptom for item in criteria for symptom in item["symptoms"])
        print(f"Matched symptom(s): {', '.join(symptoms)}", file=output)
        source_ids = list(dict.fromkeys([*_sources(criteria), *(source_ids or [])]))
    if source_ids:
        print(f"Source(s): {', '.join(dict.fromkeys(source_ids))}", file=output)


def _run_population(
    population: dict[str, Any],
    population_id: str,
    age: tuple[str, int],
    input_fn: Callable[[str], str],
    output: TextIO,
) -> None:
    red = population["red"]
    for question in red["questions"]:
        age_case = question.get("automatic_age_case")
        if age_case and age_case_matches(age_case, age):
            _result(output, "red", red["destination"], [question])
            return

    pregnancy = _ask_choice(input_fn, "Is the fictional patient pregnant?")
    unresolved: list[dict[str, Any]] = []

    for question in red["questions"]:
        if "automatic_age_case" in question:
            continue
        if not question_applies(question, age, pregnancy):
            continue
        answer = _ask_choice(input_fn, question["question"])
        if answer == "yes":
            _result(output, "red", red["destination"], [question])
            return
        if answer == "unsure":
            unresolved.append(question)

    for group in red.get("any_two_groups", []):
        group_yes: list[dict[str, Any]] = []
        group_unknown: list[dict[str, Any]] = []
        for question in group["questions"]:
            answer = _ask_choice(input_fn, question["question"])
            if answer == "yes":
                group_yes.append(question)
            elif answer == "unsure":
                group_unknown.append(question)
        if len(group_yes) >= group["minimum_yes"]:
            _result(output, "red", red["destination"], group_yes)
            return
        if group_unknown:
            unresolved.extend(group_unknown)

    if pregnancy == "yes":
        for question in red.get("pregnancy_questions", []):
            answer = _ask_choice(input_fn, question["question"])
            if answer == "yes":
                _result(output, "red", red["destination"], [question])
                return
            if answer == "unsure":
                unresolved.append(question)
    elif pregnancy == "unsure":
        unresolved.append({"symptoms": ["pregnancy status"], "source_ids": []})

    if unresolved:
        _result(
            output,
            "clinical_review",
            "An applicable red criterion could not be ruled out.",
            unresolved,
            ["who_iitt_adult" if population_id == "adult_12_plus" else "who_iitt_child"],
        )
        return

    yellow = population["yellow"]
    for case in yellow.get("automatic_cases", []):
        if case.get("age_case") and age_case_matches(case["age_case"], age):
            _result(output, "yellow", yellow["destination"], [case])
            return
        if case.get("condition") == "pregnant_no_red" and pregnancy == "yes":
            _result(output, "yellow", yellow["destination"], [case])
            return

    yellow_unknown: list[dict[str, Any]] = []
    for question in yellow["questions"]:
        if not question_applies(question, age, pregnancy):
            continue
        answer = _ask_choice(input_fn, question["question"])
        if answer == "yes":
            _result(output, "yellow", yellow["destination"], [question])
            return
        if answer == "unsure":
            yellow_unknown.append(question)
    if yellow_unknown:
        _result(output, "clinical_review", "An applicable yellow criterion could not be confirmed or ruled out.", yellow_unknown)
        return

    vital_unknown: list[dict[str, Any]] = []
    vital_yes: list[dict[str, Any]] = []
    for question in population["high_risk_vitals"]:
        if not question_applies(question, age, pregnancy):
            continue
        answer = _ask_choice(input_fn, question["question"])
        if answer == "yes":
            vital_yes.append(question)
        elif answer == "unsure":
            vital_unknown.append(question)
    if vital_yes or vital_unknown:
        matched = vital_yes or vital_unknown
        _result(
            output,
            "clinical_review",
            "WHO IITT calls for up-triage or immediate review by a supervising clinician for high-risk vital signs or clinical concern.",
            matched,
        )
        return
    _result(output, "green", "Move to low-acuity or waiting area.", source_ids=_sources(population["high_risk_vitals"]))


def run_chat(
    rules: dict[str, Any],
    input_fn: Callable[[str], str] = input,
    output: TextIO = sys.stdout,
) -> None:
    validate_rules(rules)
    print("WHO IITT academic triage simulation.", file=output)
    age = _ask_age(input_fn)
    selected_group = age_group(age)
    _run_population(rules["age_groups"][selected_group], selected_group, age, input_fn, output)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the WHO IITT age-specific academic triage rules.")
    parser.add_argument("--rules", type=Path, default=RULES_PATH, help="Path to the JSON rules file.")
    parser.add_argument("--validate", action="store_true", help="Validate the rules file without starting chat.")
    args = parser.parse_args(argv)
    try:
        rules = load_rules(args.rules)
        if args.validate:
            for group_id, population in rules["age_groups"].items():
                count = (
                    len(population["red"]["questions"])
                    + sum(len(group["questions"]) for group in population["red"].get("any_two_groups", []))
                    + len(population["red"].get("pregnancy_questions", []))
                    + len(population["yellow"]["questions"])
                    + len(population["yellow"].get("automatic_cases", []))
                    + len(population["high_risk_vitals"])
                )
                print(f"{group_id}: {count} criteria/questions")
            return 0
        run_chat(rules)
    except KeyboardInterrupt:
        print("\nSimulation stopped.", file=sys.stderr)
        return 130
    except RulesError as exc:
        print(f"Rules error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
