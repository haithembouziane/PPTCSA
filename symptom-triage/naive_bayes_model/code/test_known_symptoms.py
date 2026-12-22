#!/usr/bin/env python3
"""Test the model when the user gives K symptoms (default 5).

For each test patient, K of the patient's real features are set to 1: the
initial evidence plus K-1 others picked at random. Every other feature is
unknown. Patients with fewer than K features give all they have.

Then, for a sample of patients, the question loop continues from those K
symptoms: the model asks the best information-gain question, and the
patient's record answers it.

  python3 code/test_known_symptoms.py              # K = 5
  python3 code/test_known_symptoms.py --k 3 --binary-only
Writes model/metrics_known_<K>.json.
"""

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nb import NaiveBayesTriage  # noqa: E402
from train import build_features, load_json, read_patients  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--k", type=int, default=5, help="Number of known symptoms.")
    p.add_argument("--binary-only", action="store_true",
                   help="Pick only yes/no symptoms (no pain locations or scales), like plain keywords.")
    p.add_argument("--loop-patients", type=int, default=500)
    p.add_argument("--loop-questions", type=int, default=10)
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args()

    model = NaiveBayesTriage.load(ROOT / "model" / "naive_bayes_model.json")
    _, defaults = build_features(load_json("release_evidences.json"), load_json("evidence_code_to_symptom_name.json"))
    btype = {f["name"]: f["data_type"] for f in model.features}
    rng = random.Random(args.seed)

    cases = []
    for patho, feats, initial in read_patients(ROOT / "data" / "release_test_patients", defaults):
        pool = sorted(f for f in feats if f != initial and (not args.binary_only or btype[f] == "B"))
        known = [initial] + rng.sample(pool, min(args.k - 1, len(pool)))
        cases.append((patho, feats, known))

    result = {"k": args.k, "binary_only": args.binary_only, "patients": len(cases),
              "patients_with_fewer_than_k": sum(len(c[2]) < args.k for c in cases)}
    for unknown in ("zero", "skip"):
        hits = [0, 0, 0]
        sev_hits = 0
        for patho, _, known in cases:
            ranked = model.predict({f: 1 for f in known}, top=5, unknown=unknown)
            names = [r["pathology"] for r in ranked]
            for j, k in enumerate((1, 3, 5)):
                hits[j] += patho in names[:k]
            true_sev = model.severity[model.classes.index(patho)]
            sev_hits += ranked[0]["severity"] == true_sev
        n = len(cases)
        result[f"unknown_{unknown}"] = {"top1": round(hits[0] / n, 4), "top3": round(hits[1] / n, 4),
                                        "top5": round(hits[2] / n, 4),
                                        "top1_severity_correct": round(sev_hits / n, 4)}
        print(f"{args.k} known, unknown={unknown}: {result[f'unknown_{unknown}']}", file=sys.stderr)

    sample = cases[:]
    rng.shuffle(sample)
    sample = sample[:args.loop_patients]
    for unknown in ("zero", "skip"):
        curve = {}
        for q_target in range(args.loop_questions + 1):
            curve[q_target] = 0
        for patho, feats, known in sample:
            answers = {f: 1 for f in known}
            for q in range(args.loop_questions + 1):
                if model.predict(answers, top=1, unknown=unknown)[0]["pathology"] == patho:
                    curve[q] += 1
                if q == args.loop_questions:
                    break
                nxt = model.next_questions(answers, top_k=5, n=1, unknown=unknown)
                if nxt:
                    answers[nxt[0]["feature"]] = 1 if nxt[0]["feature"] in feats else 0
        m = len(sample)
        result[f"loop_from_k_unknown_{unknown}"] = {"patients": m,
                                                    "top1_after_q_questions": {str(q): round(c / m, 4) for q, c in curve.items()}}
        print(f"loop from {args.k} known, unknown={unknown}: "
              f"{ {q: round(c / m, 3) for q, c in curve.items() if q in (0, 1, 3, 5, 10)} }", file=sys.stderr)

    out = ROOT / "model" / f"metrics_known_{args.k}{'_binary' if args.binary_only else ''}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print(f"Wrote {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
