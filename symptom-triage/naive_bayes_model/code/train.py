#!/usr/bin/env python3
"""Train the Bernoulli Naive Bayes model and evaluate it.

Inputs (data/):
  release_{train,validate,test}_patients   standardized patient files (Step 0)
  release_evidences.json                   evidence types, default values, questions
  release_conditions.json                  severity of each pathology
  evidence_code_to_symptom_name.json       E_xx -> standardized name

Outputs (model/):
  naive_bayes_model.json    classes, severity, priors, P(feature | pathology), feature metadata
  symptom_vocabulary.csv    every feature name with its question; use it for keyword extraction
  metrics.json              accuracy on validate/test and the question-loop simulation

Features
  * binary evidence            -> one feature, its name (e.g. "dyspn")
  * categorical / multi-choice -> one feature per non-default value
                                  (e.g. "douleurxx_endroitducorps_@_V_29")
  The default value (pain location "nowhere", travel "N", scale 0) means
  "not present", so it is not a feature.
  P(feature | pathology) uses Laplace smoothing: (count + alpha) / (n + 2 alpha).
"""

import argparse
import csv
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nb import NaiveBayesTriage  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MODEL_DIR = ROOT / "model"
SEP = "_@_"


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--alpha", type=float, default=1.0, help="Laplace smoothing.")
    p.add_argument("--sim-patients", type=int, default=500, help="Test patients in the question-loop simulation.")
    p.add_argument("--sim-questions", type=int, default=20, help="Questions per simulated patient.")
    p.add_argument("--top-k", type=int, default=5, help="Pathologies used for information gain.")
    p.add_argument("--seed", type=int, default=0)
    return p.parse_args()


def load_json(name):
    with open(DATA / name, encoding="utf-8") as f:
        return json.load(f)


def parse_list(text):
    text = text.strip()[1:-1]
    return [t.strip().strip("'\"") for t in text.split(",") if t.strip().strip("'\"")]


def build_features(evidences, code_map):
    """One entry per feature, with the text needed to ask about it."""
    features, defaults = [], {}
    for code, ev in evidences.items():
        name = code_map[code]
        parent_code = ev["code_question"]
        # 5 binary evidences (E_69, E_37, E_118, E_123, E_87) name a parent that is not
        # in the dataset; they get no parent, so they can always be asked.
        parent = code_map.get(parent_code) if parent_code != code else None
        common = {"evidence": name, "code": code, "data_type": ev["data_type"], "parent": parent,
                  "is_antecedent": ev["is_antecedent"], "question_en": ev["question_en"]}
        if ev["data_type"] == "B":
            features.append({"name": name, **common, "value": None, "value_label": None,
                             "prompt": ev["question_en"]})
            continue
        default = str(ev["default_value"])
        defaults[name] = default
        meaning = ev.get("value_meaning", {})
        for v in ev["possible-values"]:
            v = str(v)
            if v == default:
                continue
            label = meaning.get(v, {}).get("en") or v
            if label == v and v.isdigit():
                label = f"{v} out of 10"
            features.append({"name": f"{name}{SEP}{v}", **common, "value": v, "value_label": label,
                             "prompt": f"{ev['question_en']} ({label}?)"})
    return features, defaults


def read_patients(path, defaults):
    """Yield (pathology, set of feature names, initial evidence) per patient."""
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            feats = set()
            for tok in parse_list(row["EVIDENCES"]):
                name, sep, value = tok.partition(SEP)
                if sep and defaults.get(name) == value:
                    continue
                feats.add(tok)
            yield row["PATHOLOGY"], feats, row["INITIAL_EVIDENCE"].strip()


def evaluate(model, path, defaults, initial_only=False):
    """Top-1/3/5 accuracy with every evidence known (unknown = 0), or with only the initial evidence."""
    idx, cls = model.index, {c: i for i, c in enumerate(model.classes)}
    hits = Counter()
    n = 0
    for patho, feats, initial in read_patients(path, defaults):
        s = list(model.base)
        for f in ([initial] if initial_only else feats):
            d = [row[idx[f]] for row in model.delta]
            s = [a + b for a, b in zip(s, d)]
        rank = sorted(range(len(s)), key=lambda c: -s[c])
        pos = rank.index(cls[patho])
        n += 1
        for k in (1, 3, 5):
            hits[k] += pos < k
    return {"patients": n, **{f"top{k}_accuracy": round(hits[k] / n, 4) for k in (1, 3, 5)}}


def simulate(model, path, defaults, n_patients, n_questions, top_k, unknown, seed):
    """Start from the initial evidence, ask the best IG question, answer from the patient's record."""
    patients = list(read_patients(path, defaults))
    random.Random(seed).shuffle(patients)
    patients = patients[:n_patients]
    checkpoints = sorted({0, 1, 3, 5, 10, 15, n_questions} & set(range(n_questions + 1)))
    hits = {q: Counter() for q in checkpoints}
    yes_answers = 0
    for patho, feats, initial in patients:
        answers = {initial: 1}
        for q in range(n_questions + 1):
            if q in checkpoints:
                ranked = [r["pathology"] for r in model.predict(answers, top=5, unknown=unknown)]
                for k in (1, 3, 5):
                    hits[q][k] += patho in ranked[:k]
            if q == n_questions:
                break
            nxt = model.next_questions(answers, top_k=top_k, n=1, unknown=unknown)
            if not nxt:
                continue
            f = nxt[0]["feature"]
            answers[f] = 1 if f in feats else 0
            yes_answers += answers[f]
    n = len(patients)
    return {"patients": n, "questions": n_questions, "top_k_for_information_gain": top_k,
            "unknown_handling": unknown,
            "share_of_questions_answered_yes": round(yes_answers / (n * n_questions), 4),
            "accuracy_after_q_questions": {str(q): {f"top{k}": round(hits[q][k] / n, 4) for k in (1, 3, 5)}
                                           for q in checkpoints}}


def main():
    args = parse_args()
    t0 = time.time()
    evidences = load_json("release_evidences.json")
    # In the data a yes means UNABLE; the released question asks the opposite.
    evidences["E_150"]["question_en"] = "Are you unable to pass stools or gas since your symptoms increased?"
    conditions = load_json("release_conditions.json")
    code_map = load_json("evidence_code_to_symptom_name.json")
    features, defaults = build_features(evidences, code_map)
    fidx = {f["name"]: i for i, f in enumerate(features)}

    severity_by_name = {c["cond-name-eng"]: c["severity"] for c in conditions.values()}

    # Count.
    class_n = Counter()
    counts = {}
    for patho, feats, _ in read_patients(DATA / "release_train_patients", defaults):
        class_n[patho] += 1
        row = counts.setdefault(patho, [0] * len(features))
        for f in feats:
            row[fidx[f]] += 1
    classes = sorted(class_n)
    missing = [c for c in classes if c not in severity_by_name]
    if missing:
        sys.exit(f"Error: no severity in release_conditions.json for {missing}")
    total = sum(class_n.values())
    a = args.alpha
    model_data = {
        "description": "Bernoulli Naive Bayes on DDXPlus standardized symptom features.",
        "alpha": a,
        "trained_on": "release_train_patients",
        "classes": classes,
        "severity": [severity_by_name[c] for c in classes],
        "prior": [class_n[c] / total for c in classes],
        "class_counts": [class_n[c] for c in classes],
        "features": features,
        "theta": [[round((counts[c][i] + a) / (class_n[c] + 2 * a), 8) for i in range(len(features))]
                  for c in classes],
    }
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    with open(MODEL_DIR / "naive_bayes_model.json", "w", encoding="utf-8") as f:
        json.dump(model_data, f, ensure_ascii=False)
    seen = [sum(counts[c][i] for c in classes) for i in range(len(features))]
    with open(MODEL_DIR / "symptom_vocabulary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["feature", "evidence_code", "type", "is_antecedent", "parent_feature",
                    "question_en", "value", "value_label", "train_patients_with_feature"])
        for ft, s in zip(features, seen):
            w.writerow([ft["name"], ft["code"], ft["data_type"], ft["is_antecedent"], ft["parent"] or "",
                        ft["question_en"], ft["value"] or "", ft["value_label"] or "", s])
    print(f"Trained on {total:,} patients, {len(classes)} pathologies, {len(features)} features "
          f"({sum(1 for s in seen if s == 0)} never seen in training) in {time.time() - t0:.0f}s.",
          file=sys.stderr)

    model = NaiveBayesTriage(model_data)
    metrics = {"features": len(features), "train_patients": total}
    for split in ("validate", "test"):
        path = DATA / f"release_{split}_patients"
        metrics[f"{split}_all_evidence"] = evaluate(model, path, defaults)
        metrics[f"{split}_initial_evidence_only"] = evaluate(model, path, defaults, initial_only=True)
        print(f"{split}: all evidence {metrics[f'{split}_all_evidence']}; "
              f"initial only {metrics[f'{split}_initial_evidence_only']}", file=sys.stderr)
    for unknown in ("zero", "skip"):
        r = simulate(model, DATA / "release_test_patients", defaults, args.sim_patients,
                     args.sim_questions, args.top_k, unknown, args.seed)
        metrics[f"question_loop_simulation_unknown_{unknown}"] = r
        print(f"simulation (unknown={unknown}): {json.dumps(r['accuracy_after_q_questions'])}", file=sys.stderr)
    with open(MODEL_DIR / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
        f.write("\n")
    print(f"Done in {time.time() - t0:.0f}s. Wrote {MODEL_DIR}.", file=sys.stderr)


if __name__ == "__main__":
    main()
