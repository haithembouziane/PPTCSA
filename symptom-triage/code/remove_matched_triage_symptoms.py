#!/usr/bin/env python3
"""Step 2: remove the WHO triage symptoms that have a DDXPlus match.

Reads the WHO/DDXPlus mapping, takes every WHO symptom with match_status
"match", removes it from every "symptoms" list in the WHO triage rules, and
drops any question whose "symptoms" list becomes empty. Then writes the
updated rules and the sorted list of WHO symptom names that remain.

The original WHO triage file (triage_rules.json) is not in the input folder,
so by default the script reads output/WHO/WHO_data.json and rewrites it in
place. That is safe to repeat: a second run removes nothing. Pass
--who-input to start from the original file instead.
"""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WHO_DIR = ROOT / "output" / "WHO"


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mapping", type=Path, default=ROOT / "input" / "mapping_WHO_DDXPlus.json")
    p.add_argument("--who-input", type=Path, default=WHO_DIR / "WHO_data.json",
                   help="WHO triage rules to read (default: the current output file).")
    p.add_argument("--who-output", type=Path, default=WHO_DIR / "WHO_data.json")
    p.add_argument("--symptoms-output", type=Path, default=WHO_DIR / "WHO_unique_symptoms.txt")
    return p.parse_args()


def remove_matched(node, matched, stats):
    """Walk the rules; strip matched symptoms and drop emptied questions in place."""
    if isinstance(node, dict):
        for value in node.values():
            remove_matched(value, matched, stats)
    elif isinstance(node, list):
        kept = []
        for item in node:
            if isinstance(item, dict) and isinstance(item.get("symptoms"), list):
                before = len(item["symptoms"])
                item["symptoms"] = [s for s in item["symptoms"] if s not in matched]
                stats["entries"] += before - len(item["symptoms"])
                if not item["symptoms"]:
                    stats["questions"] += 1
                    continue
            remove_matched(item, matched, stats)
            kept.append(item)
        node[:] = kept


def collect(node, found, counts):
    if isinstance(node, dict):
        if isinstance(node.get("symptoms"), list):
            counts["questions"] += 1
            found.update(node["symptoms"])
        for value in node.values():
            collect(value, found, counts)
    elif isinstance(node, list):
        for item in node:
            collect(item, found, counts)


def main():
    args = parse_args()
    with open(args.mapping, encoding="utf-8") as f:
        mapping = json.load(f)
    with open(args.who_input, encoding="utf-8") as f:
        who = json.load(f)

    matched = {m["who_symptom"] for m in mapping["mappings"] if m.get("match_status") == "match"}

    stats = {"entries": 0, "questions": 0}
    remove_matched(who, matched, stats)

    remaining, counts = set(), {"questions": 0}
    collect(who, remaining, counts)
    left_over = remaining & matched

    args.who_output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.who_output, "w", encoding="utf-8") as f:
        json.dump(who, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(args.symptoms_output, "w", encoding="utf-8") as f:
        f.write("".join(s + "\n" for s in sorted(remaining, key=str.casefold)))

    print(f"WHO symptoms with status 'match': {len(matched)}")
    print(f"Removed {stats['entries']} symptom entries and {stats['questions']} questions.")
    print(f"Questions left: {counts['questions']}; unique symptom names: {len(remaining)}")
    print(f"Matched names left: {len(left_over)}")


if __name__ == "__main__":
    main()
