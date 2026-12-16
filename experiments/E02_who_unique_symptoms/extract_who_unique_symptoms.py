#!/usr/bin/env python3
"""Extract the ordered, unique WHO symptom names from WHO_data.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Iterator

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = PROJECT_ROOT / "results/WHO/WHO_data.json"
DEFAULT_OUTPUT = PROJECT_ROOT / "results/WHO/WHO_unique_symptoms.txt"


def symptom_lists(node: Any) -> Iterator[list[str]]:
    """Yield each symptoms list in document order, recursively."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "symptoms" and isinstance(value, list):
                yield value
            else:
                yield from symptom_lists(value)
    elif isinstance(node, list):
        for value in node:
            yield from symptom_lists(value)


def extract_unique_symptoms(data: Any) -> list[str]:
    names = []
    seen = set()
    for symptoms in symptom_lists(data):
        for name in symptoms:
            if not isinstance(name, str):
                raise ValueError(f"WHO symptom names must be strings, got {name!r}")
            if name and name not in seen:
                seen.add(name)
                names.append(name)
    return sorted(names, key=str.casefold)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    with args.input.open(encoding="utf-8") as source_file:
        data = json.load(source_file)
    names = extract_unique_symptoms(data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("".join(f"{name}\n" for name in names), encoding="utf-8")
    print(f"Wrote {len(names)} unique WHO symptoms to {args.output}")


if __name__ == "__main__":
    main()
