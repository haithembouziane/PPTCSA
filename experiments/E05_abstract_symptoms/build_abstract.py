#!/usr/bin/env python3
"""E05: give each symptom key an abstract form: concept {attribute: value}.

Inputs:
  results/symptoms/symptoms.json                              keys, types, evidence codes, values
  experiments/E05_abstract_symptoms/abstract_source.yaml      curated abstract forms

Outputs:
  results/abstract/abstract_symptoms.json
  results/abstract/abstract_symptoms_report.md

The build is deterministic. The same inputs give the same output bytes.
The script stops with exit code 1 if it finds an error.

Usage:
  python3 experiments/E05_abstract_symptoms/build_abstract.py
  python3 experiments/E05_abstract_symptoms/build_abstract.py --check
  python3 experiments/E05_abstract_symptoms/build_abstract.py --show E_14 E_55_@_V_159 "snake bite"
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

EXPERIMENT_ID = "E05_abstract_symptoms"
EXPERIMENT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = EXPERIMENT_DIR.parents[1]

SYMPTOMS = PROJECT_ROOT / "results/symptoms/symptoms.json"
SOURCE = EXPERIMENT_DIR / "abstract_source.yaml"
OUTPUT_DIR = PROJECT_ROOT / "results/abstract"
OUTPUT_JSON = "abstract_symptoms.json"
OUTPUT_REPORT = "abstract_symptoms_report.md"

TYPES = ("symptom", "attribute", "sign", "measurement", "event", "context")
FIELDS = {"type", "concept", "attributes", "parent", "note"}
ANY = "any"
SLOT = "?"
SEPARATOR = "_@_"
NAME = re.compile(r"^[a-z0-9_]+$")
VALUE_WITH_CODE = re.compile(r"^(.*) \((V_\d+)\)$")


class UniqueKeyLoader(yaml.SafeLoader):
    """YAML loader that does not accept the same key two times."""


def _unique_mapping(loader, node):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node)
        if key in seen:
            raise ValueError(f"duplicate YAML key: {key} (line {key_node.start_mark.line + 1})")
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep=True)


UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_yaml(path: Path) -> dict:
    return yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueKeyLoader)


def form_text(concepts: list[str], attributes: dict[str, str]) -> str:
    """Return the readable form, for example: pain {location: chest, context: at_rest}."""
    return f"{'|'.join(concepts)} {{{', '.join(f'{k}: {v}' for k, v in attributes.items())}}}"


def check_entry(key: str, entry, value_type: str | None) -> list[str]:
    if not isinstance(entry, dict):
        return [f"{key}: the entry is not a mapping"]
    errors = []
    if set(entry) - FIELDS:
        errors.append(f"{key}: unknown fields {sorted(set(entry) - FIELDS)}")
    if entry.get("type") not in TYPES:
        errors.append(f"{key}: wrong type {entry.get('type')!r}")
    concept = entry.get("concept")
    concepts = concept if isinstance(concept, list) else [concept]
    if not concepts or not all(isinstance(c, str) and NAME.match(c) for c in concepts):
        errors.append(f"{key}: wrong concept {concept!r}")
    attributes = entry.get("attributes", {})
    if not isinstance(attributes, dict):
        return errors + [f"{key}: attributes is not a mapping"]
    for name, value in attributes.items():
        if not (isinstance(name, str) and NAME.match(name)
                and isinstance(value, str) and (value == SLOT or NAME.match(value))):
            errors.append(f"{key}: wrong attribute {name!r}: {value!r}")
    slots = sum(value == SLOT for value in attributes.values())
    expected = 1 if value_type in ("C", "M") else 0
    if slots != expected:
        errors.append(f"{key}: {slots} slots, but a key of type {value_type} needs {expected}")
    return errors


def contains(general: dict, specific: dict) -> bool:
    """True if the specific form has all the details of the general form, and more."""
    if "slot" in general or general["concepts"] == [ANY]:
        return False
    return (set(specific["concepts"]) <= set(general["concepts"])
            and general["attributes"].items() <= specific["attributes"].items()
            and (set(specific["concepts"]) != set(general["concepts"])
                 or general["attributes"] != specific["attributes"]))


def add_parents(entries: dict, source: dict) -> list[str]:
    """Add the direct parents to each entry: from the forms, and from the YAML field."""
    errors, above = [], {}
    for key, entry in entries.items():
        extra = source[key].get("parent", [])
        extra = extra if isinstance(extra, list) else [extra]
        for parent in extra:
            if parent not in entries:
                errors.append(f"{key}: unknown parent {parent!r}")
        above[key] = {other for other, form in entries.items() if contains(form, entry)}
        for parent in extra:
            if parent in above[key]:
                errors.append(f"{key}: the form already shows the parent {parent!r}, remove it")
        above[key] |= {parent for parent in extra if parent in entries}

    def ancestors(key: str, path: tuple = ()) -> set:
        if key in path:
            raise ValueError(f"parent cycle: {' -> '.join((*path, key))}")
        return above[key].union(*(ancestors(parent, (*path, key)) for parent in above[key]))

    for key, entry in entries.items():
        try:
            remote = set().union(*(ancestors(parent, (key,)) for parent in above[key]))
        except ValueError as error:
            errors.append(str(error))
            continue
        entry["parents"] = [parent for parent in entries if parent in above[key] - remote]
    return errors


def build(symptoms: dict, source: dict) -> tuple[dict, list[str]]:
    errors = [f"{key}: missing in the YAML source" for key in symptoms if key not in source]
    errors += [f"{key}: not in symptoms.json" for key in source if key not in symptoms]
    entries = {}
    by_form = defaultdict(list)
    for key, schema in symptoms.items():
        if key not in source:
            continue
        item = source[key]
        problems = check_entry(key, item, schema.get("type"))
        if problems:
            errors += problems
            continue
        concepts = item["concept"] if isinstance(item["concept"], list) else [item["concept"]]
        attributes = item.get("attributes", {})
        code = schema.get("evidence_code")
        entry = {
            "type": item["type"],
            "concepts": concepts,
            "attributes": attributes,
            "form": form_text(concepts, attributes),
            "evidence_code": code,
        }
        slot = next((name for name, value in attributes.items() if value == SLOT), None)
        if slot:
            entry["slot"] = slot
            entry["values"] = {}
            for value in schema["values"]:
                match = VALUE_WITH_CODE.match(value)
                label, value_code = match.groups() if match else (value, value)
                entry["values"][f"{code}{SEPARATOR}{value_code}"] = label
        if "note" in item:
            entry["note"] = item["note"]
        entries[key] = entry
        by_form[(frozenset(concepts), frozenset(attributes.items()))].append(key)
    errors += [f"same abstract form for {keys}" for keys in by_form.values() if len(keys) > 1]
    errors += add_parents(entries, source)
    return entries, errors


class Codec:
    """Change DDXPlus codes (or WHO keys) to abstract forms, and back."""

    def __init__(self, entries: dict):
        self._forms = {}
        for key, entry in entries.items():
            if "slot" in entry:
                for code, label in entry["values"].items():
                    self._forms[code] = {
                        "concepts": entry["concepts"],
                        "attributes": {**entry["attributes"], entry["slot"]: label},
                    }
            else:
                self._forms[entry["evidence_code"] or key] = {
                    "concepts": entry["concepts"], "attributes": entry["attributes"]}
        self._codes = {}
        for code, form in self._forms.items():
            identity = self._identity(form)
            if identity in self._codes:
                raise ValueError(f"{code} and {self._codes[identity]} have the same form")
            self._codes[identity] = code

    @staticmethod
    def _identity(form: dict):
        return frozenset(form["concepts"]), frozenset(form["attributes"].items())

    @property
    def codes(self) -> list[str]:
        return list(self._forms)

    def encode(self, code: str) -> dict:
        return self._forms[code]

    def decode(self, form: dict) -> str:
        return self._codes[self._identity(form)]


def render_json(entries: dict) -> str:
    return json.dumps(entries, ensure_ascii=False, indent=2) + "\n"


def render_report(entries: dict, errors: list[str], codec: Codec | None, source: Path) -> str:
    lines = [f"# {EXPERIMENT_ID} report", "", "## Inputs", "", "| File | SHA-256 |", "|---|---|"]
    for path in (SYMPTOMS, source):
        path = path.resolve()
        name = path.relative_to(PROJECT_ROOT).as_posix() if path.is_relative_to(PROJECT_ROOT) else path.name
        lines.append(f"| `{name}` | `{hashlib.sha256(path.read_bytes()).hexdigest()}` |")
    concepts = defaultdict(list)
    for key, entry in entries.items():
        for concept in entry["concepts"]:
            concepts[concept].append(key)
    attributes = {name for entry in entries.values() for name in entry["attributes"]}
    lines += ["", "## Counts", "", f"- Keys: {len(entries)}",
              f"- Concepts (without `{ANY}`): {len(set(concepts) - {ANY})}",
              f"- Attribute names: {len(attributes)}"]
    if codec:
        good = sum(codec.decode(codec.encode(code)) == code for code in codec.codes)
        lines.append(f"- Codes that convert to an abstract form and back: {good} of {len(codec.codes)}")
    lines += ["", "| Type | DDXPlus keys | WHO keys | Total |", "|---|---|---|---|"]
    count = Counter((e["type"], bool(e["evidence_code"])) for e in entries.values())
    for name in TYPES:
        ddx, who = count[name, True], count[name, False]
        lines.append(f"| {name} | {ddx} | {who} | {ddx + who} |")
    lines += ["", "## Concepts with two or more keys", "", "| Concept | Keys |", "|---|---|"]
    for concept, keys in sorted(concepts.items(), key=lambda item: (-len(item[1]), item[0])):
        if len(keys) > 1:
            lines.append(f"| `{concept}` | {len(keys)}: {', '.join(f'`{key}`' for key in keys)} |")
    lines += ["", "## General keys and their more specific keys", "",
              "If a specific key is true, its general key is also true.", "",
              "| General key | More specific keys |", "|---|---|"]
    for key in entries:
        children = [child for child, entry in entries.items() if key in entry["parents"]]
        if children:
            lines.append(f"| `{key}` | {', '.join(f'`{child}`' for child in children)} |")
    lines += ["", "## Keys to review", ""]
    lines += [f"- `{key}`: one or more of {', '.join(f'`{c}`' for c in e['concepts'])}"
              for key, e in entries.items() if len(e["concepts"]) > 1]
    lines += [f"- `{key}`: {e['note']}" for key, e in entries.items() if "note" in e]
    lines += ["", f"## Errors ({len(errors)})", ""]
    lines += [f"- {item}" for item in errors] or ["None."]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="validate only, write nothing")
    parser.add_argument("--show", nargs="+", metavar="CODE",
                        help="print the abstract form of these codes, write nothing")
    parser.add_argument("--output", type=Path, default=OUTPUT_DIR, help="output folder")
    parser.add_argument("--source", type=Path, default=SOURCE, help="source YAML")
    args = parser.parse_args(argv)

    entries, errors = build(load_json(SYMPTOMS), load_yaml(args.source))
    codec = None
    if not errors:
        try:
            codec = Codec(entries)
        except ValueError as error:
            errors.append(str(error))
    for item in errors:
        print(f"ERROR: {item}", file=sys.stderr)

    if args.show and codec:
        for code in args.show:
            if code not in codec.codes:
                print(f"ERROR: unknown code {code}", file=sys.stderr)
                return 1
            form = codec.encode(code)
            print(f"{code} -> {form_text(form['concepts'], form['attributes'])}")
        return 0

    print(f"{len(entries)} keys, {len(errors)} errors")
    if not args.check and not args.show:
        args.output.mkdir(parents=True, exist_ok=True)
        if not errors:
            (args.output / OUTPUT_JSON).write_text(render_json(entries), encoding="utf-8")
        (args.output / OUTPUT_REPORT).write_text(
            render_report(entries, errors, codec, args.source), encoding="utf-8")
        print(f"Wrote {args.output}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
