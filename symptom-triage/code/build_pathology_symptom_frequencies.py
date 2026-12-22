#!/usr/bin/env python3
"""Step 1: build symptom frequencies for each DDXPlus pathology.

Reads the three DDXPlus patient files, groups the patients by pathology and
writes one record per pathology with its severity, patient count and the
frequency of each of its symptoms (and of each symptom value).

Rules (see README section 5):
  * symptom frequency = % of the pathology's patients who have the symptom
  * value frequency   = % of the patients with the symptom who have the value
  * value label       = "<English name> (<code>)", or the raw value when the
                        value has no English name (e.g. pain scale 0-10)
  * --include-defaults also counts the default value of type C / M evidences
"""

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INPUT = ROOT / "input"
PATIENT_FILES = [
    INPUT / "release_train_patients",
    INPUT / "release_validate_patients",
    INPUT / "release_test_patients",
]


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--conditions", type=Path, default=INPUT / "release_conditions.json")
    p.add_argument("--evidences", type=Path, default=INPUT / "release_evidences.json")
    p.add_argument("--code-map", type=Path, default=INPUT / "evidence_code_to_symptom_name.json",
                   help="Maps evidence codes (E_xx) to French symptom names.")
    p.add_argument("--patients", type=Path, nargs="+", default=PATIENT_FILES,
                   help="Patient CSV files (default: train, validate, test).")
    p.add_argument("--output", type=Path, default=ROOT / "output" / "DDXPlus" / "DDXPlus_Final_Symptoms.json")
    p.add_argument("--include-defaults", action="store_true",
                   help="Count the default value of type C and type M evidences.")
    return p.parse_args()


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def parse_evidences(text):
    """Turn "['E_53', 'E_55_@_V_29', 'E_56_@_6']" into [(code, value-or-None), ...]."""
    text = text.strip()[1:-1]
    out = []
    if not text:
        return out
    for tok in text.split(","):
        tok = tok.strip().strip("'\"")
        if not tok:
            continue
        code, sep, value = tok.partition("_@_")
        out.append((code, value if sep else None))
    return out


def natural_key(value):
    """Sort key: "2" < "10" and "V_18" < "V_46"."""
    prefix, _, number = value.rpartition("_")
    return (prefix, int(number)) if number.isdigit() else (value, 0)


def pct(part, whole):
    return round(100.0 * part / whole, 2) if whole else 0.0


def main():
    args = parse_args()
    conditions = load_json(args.conditions)
    evidences = load_json(args.evidences)
    code_to_name = load_json(args.code_map)

    # Patient files name pathologies by their French key; accept English too.
    pathology_key = {}
    for key, cond in conditions.items():
        for alias in (key, cond.get("condition_name"), cond.get("cond-name-fr"), cond.get("cond-name-eng")):
            if alias:
                pathology_key.setdefault(alias, key)

    defaults = {code: str(ev["default_value"]) for code, ev in evidences.items()}

    patient_count = Counter()
    symptom_count = defaultdict(Counter)                          # pathology -> symptom -> patients
    value_count = defaultdict(lambda: defaultdict(Counter))       # pathology -> symptom -> value -> patients
    unknown_pathologies = Counter()

    for path in args.patients:
        print(f"Reading {path.name} ...", file=sys.stderr)
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                key = pathology_key.get(row["PATHOLOGY"])
                if key is None:
                    unknown_pathologies[row["PATHOLOGY"]] += 1
                    continue
                patient_count[key] += 1

                values_by_code = defaultdict(list)
                for code, value in parse_evidences(row["EVIDENCES"]):
                    values_by_code[code].append(value)

                for code, values in values_by_code.items():
                    name = code_to_name.get(code)
                    if name is None:
                        continue
                    if evidences[code]["data_type"] == "B":
                        symptom_count[key][name] += 1
                        continue
                    if not args.include_defaults:
                        values = [v for v in values if v != defaults[code]]
                    values = list(dict.fromkeys(v for v in values if v is not None))
                    if not values:
                        continue
                    symptom_count[key][name] += 1
                    for v in values:
                        value_count[key][name][v] += 1

    if unknown_pathologies:
        print(f"Warning: skipped patients with unknown pathologies: {dict(unknown_pathologies)}", file=sys.stderr)

    name_to_code = {name: code for code, name in code_to_name.items()}

    result = {}
    for key, cond in conditions.items():
        n = patient_count[key]
        symptoms = {}
        for name in cond["symptoms"]:
            code = name_to_code.get(name)
            ev = evidences.get(code, {})
            dtype = ev.get("data_type", "B")
            count = symptom_count[key][name]
            rec = {"type": dtype, "frequency": pct(count, n)}
            if dtype != "B":
                meaning = ev.get("value_meaning", {})

                def label(v):
                    en = meaning.get(v, {}).get("en")
                    return f"{en} ({v})" if en else v

                # Most frequent first; ties in natural code order (2 < 10, V_18 < V_46).
                ranked = sorted(value_count[key][name].items(), key=lambda kv: (-kv[1], natural_key(kv[0])))
                rec["values"] = {label(v): pct(c, count) for v, c in ranked}
                rec["count"] = count
                rec["value_counts"] = {label(v): c for v, c in ranked}
                if dtype == "C" and ranked:
                    rec["value"] = label(ranked[0][0])
            else:
                rec["count"] = count
            symptoms[name] = rec

        result[key] = {
            "condition_name": cond.get("condition_name", key),
            "cond-name-eng": cond.get("cond-name-eng"),
            "icd10-id": cond.get("icd10-id"),
            "severity": cond.get("severity"),
            "patient_count": n,
            "symptoms": symptoms,
        }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(f"Wrote {args.output}: {len(result)} pathologies, {sum(patient_count.values()):,} patients.", file=sys.stderr)


if __name__ == "__main__":
    main()
