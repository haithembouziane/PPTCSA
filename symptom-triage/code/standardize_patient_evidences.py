#!/usr/bin/env python3
"""Step 0: replace E_xx evidence codes with standardized symptom names.

Reads the DDXPlus patient files and rewrites the EVIDENCES and
INITIAL_EVIDENCE columns with the names from
input/evidence_code_to_symptom_name.json. Run it before training.

  E_66            -> dyspn
  E_55_@_V_29     -> douleurxx_endroitducorps_@_V_29
  E_56_@_7        -> douleurxx_intens_@_7

Only the evidence code changes. The value after "_@_" (V_xx code or a
0-10 number) is kept as it is, and so are the other columns. Output files
keep the same CSV layout and file names, so code that reads the originals
can read these. The script stops if it finds a code that is not in the map.
"""

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INPUT = ROOT / "input"
PATIENT_FILES = [
    INPUT / "release_train_patients",
    INPUT / "release_validate_patients",
    INPUT / "release_test_patients",
]
SEP = "_@_"


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--code-map", type=Path, default=INPUT / "evidence_code_to_symptom_name.json")
    p.add_argument("--patients", type=Path, nargs="+", default=PATIENT_FILES)
    p.add_argument("--output-dir", type=Path, default=ROOT / "naive_bayes_model" / "data")
    return p.parse_args()


def parse_list(text):
    """Turn "['E_53', 'E_55_@_V_29']" into ['E_53', 'E_55_@_V_29']."""
    text = text.strip()[1:-1]
    return [t.strip().strip("'\"") for t in text.split(",") if t.strip().strip("'\"")]


def format_list(items):
    """Write the list back in the same Python-style form as the source."""
    return "[" + ", ".join(f"'{i}'" for i in items) + "]"


def main():
    args = parse_args()
    with open(args.code_map, encoding="utf-8") as f:
        code_map = json.load(f)
    if len(set(code_map.values())) != len(code_map):
        sys.exit("Error: the code map has duplicate names, so the renaming would lose information.")
    bad_names = [n for n in code_map.values() if SEP in n or "'" in n or "," in n]
    if bad_names:
        sys.exit(f"Error: names contain '{SEP}', quotes or commas: {bad_names}")

    def rename(token):
        code, sep, value = token.partition(SEP)
        name = code_map.get(code)
        if name is None:
            raise KeyError(code)
        return name + sep + value

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for path in args.patients:
        out_path = args.output_dir / path.name
        rows = 0
        with open(path, newline="", encoding="utf-8") as fin, \
             open(out_path, "w", newline="", encoding="utf-8") as fout:
            reader = csv.DictReader(fin)
            writer = csv.DictWriter(fout, fieldnames=reader.fieldnames, lineterminator="\n")
            writer.writeheader()
            for row in reader:
                try:
                    row["EVIDENCES"] = format_list(rename(t) for t in parse_list(row["EVIDENCES"]))
                    row["INITIAL_EVIDENCE"] = rename(row["INITIAL_EVIDENCE"].strip())
                except KeyError as e:
                    sys.exit(f"Error: {path.name} row {rows + 2}: code {e} is not in {args.code_map.name}")
                writer.writerow(row)
                rows += 1
        print(f"Wrote {out_path}: {rows:,} patients.", file=sys.stderr)


if __name__ == "__main__":
    main()
