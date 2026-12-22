#!/usr/bin/env python3
"""Severity accuracy of the best model (Naive Bayes + age/sex).

The model predicts a pathology; its severity (1 = most severe ... 5) comes from
release_conditions.json. This script checks the severity of the top-1
pathology against the severity of the true pathology.

Measures
  exact        predicted severity == true severity
  group        same urgency group: emergency (1-2), consult (3), self-care (4-5)
  under        predicted severity is LESS severe than the truth (higher number)
  over         predicted severity is MORE severe than the truth
  severe_in_top3   for severity 1-2 patients: a severity 1-2 pathology is in the top 3
  by_true_severity exact accuracy and under-triage for each true severity level

Tests: all known, 5 known, 1 known, and the question loops (1,000 patients)
from 1 and from 5 symptoms, as in compare_models.py (same seed, same picks).
  .venv/bin/python code/severity_report.py
Writes model/severity_report.json.
"""

import json
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_models import NB, load_split, make_question_picker  # noqa: E402
from train import build_features, load_json  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
GROUP = np.array([0, 0, 0, 1, 2, 2])          # severity -> 0 emergency, 1 consult, 2 self-care


def sev_metrics(probs, y, severity):
    order = np.argsort(-probs, axis=1)[:, :3]
    ps, ts = severity[order[:, 0]], severity[y]
    severe = ts <= 2
    out = {"patients": int(len(y)),
           "exact": round(float((ps == ts).mean()), 4),
           "group": round(float((GROUP[ps] == GROUP[ts]).mean()), 4),
           "under_triage": round(float((ps > ts).mean()), 4),
           "over_triage": round(float((ps < ts).mean()), 4),
           "pathology_top1": round(float((order[:, 0] == y).mean()), 4),
           "severe_with_severe_in_top3": round(float((severity[order[severe]] <= 2).any(1).mean()), 4)
           if severe.any() else None,
           "by_true_severity": {}}
    for s in range(1, 6):
        m = ts == s
        if m.any():
            out["by_true_severity"][str(s)] = {"patients": int(m.sum()),
                                               "exact": round(float((ps[m] == s).mean()), 4),
                                               "under_triage": round(float((ps[m] > s).mean()), 4)}
    return out


def main():
    rng = random.Random(0)
    mj = json.load(open(ROOT / "model" / "naive_bayes_model.json"))
    features, classes = mj["features"], mj["classes"]
    F, C = len(features), len(classes)
    fidx = {f["name"]: i for i, f in enumerate(features)}
    cidx = {c: i for i, c in enumerate(classes)}
    severity = np.array(mj["severity"])
    _, defaults = build_features(load_json("release_evidences.json"), load_json("evidence_code_to_symptom_name.json"))
    is_b = np.array([f["data_type"] == "B" for f in features])

    train = load_split(ROOT / "data" / "release_train_patients", fidx, defaults, cidx)
    test = load_split(ROOT / "data" / "release_test_patients", fidx, defaults, cidx)
    nb = NB(train, C, F, use_agesex=True)
    pick, _ = make_question_picker(nb, features)
    N = len(test["y"])

    known5 = []
    for i in range(N):
        pool = [f for f in test["pos"][i] if f != test["init"][i] and is_b[f]]
        known5.append(sorted([test["init"][i]] + rng.sample(pool, min(4, len(pool)))))
    empty = [[] for _ in range(N)]
    res = {"model": "Naive Bayes + age/sex", "severity_patients_in_test": {
        str(s): int((severity[test["y"]] == s).sum()) for s in range(1, 6)}}
    for name, yes, mode in (("all_known", test["pos"], "zero"), ("known_5", known5, "skip"),
                            ("known_1", [[i] for i in test["init"]], "skip")):
        res[name] = sev_metrics(nb.proba(yes, empty, test["age"], test["sex"], mode), test["y"], severity)
        print(name, {k: v for k, v in res[name].items() if k != "by_true_severity"}, file=sys.stderr)

    loop_idx = rng.sample(range(N), 1000)
    for lname, start in (("loop_from_1", lambda i: [test["init"][i]]), ("loop_from_5", lambda i: list(known5[i]))):
        yes = [start(i) for i in loop_idx]
        no = [[] for _ in loop_idx]
        a, s, y = test["age"][loop_idx], test["sex"][loop_idx], test["y"][loop_idx]
        pos_sets = [set(test["pos"][i]) for i in loop_idx]
        res[lname] = {}
        for q in range(11):
            if q in (0, 1, 3, 5, 10):
                res[lname][str(q)] = sev_metrics(nb.proba(yes, no, a, s), y, severity)
            if q == 10:
                break
            for j in range(len(loop_idx)):
                f = pick(yes[j], no[j], a[j], s[j])
                (yes[j] if f in pos_sets[j] else no[j]).append(f)
                yes[j].sort(); no[j].sort()
        print(lname, {q: (v["exact"], v["under_triage"]) for q, v in res[lname].items()}, file=sys.stderr)

    with open(ROOT / "model" / "severity_report.json", "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
