#!/usr/bin/env python3
"""Train the triage model (code/triage.py) and test it through its real input and output.

Training counts, for each pathology: age groups, sex, every feature and every value.
Run ../code/build_feature_map.py first. Standard Python only, about 4 minutes.

Writes  model/triage_model.json     the counts
        model/triage_metrics.json   test results
        model/input_template.json   the full input map, all null
"""
import argparse
import csv
import json
import random
import sys
import time
from bisect import bisect_right
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from triage import AGE_EDGES, ROOT, SEVERITY_LEVEL, TriageModel  # noqa: E402

DATA, MODEL = ROOT / "data", ROOT / "model"


def parse_list(text):
    return [t.strip().strip("'\"") for t in text.strip()[1:-1].split(",") if t.strip()]


def patients(split, fmap):
    """Yield (age, sex, pathology, full feature map without nulls, initial evidence)."""
    with open(DATA / f"release_{split}_patients", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            x = {}
            for tok in parse_list(row["EVIDENCES"]):
                k, _, v = tok.partition("_@_")
                d = fmap[k]
                if d["data_type"] == "binary":
                    if not v or v == d.get("yes_value"):
                        x[k] = 1
                elif v in d["_codes"]:                # the default value means "none"
                    if d["data_type"] == "multi_choice":
                        x.setdefault(k, []).append(v)
                    else:
                        x[k] = int(v) if d["data_type"] == "scale_0_10" else v
            yield int(row["AGE"]), row["SEX"], row["PATHOLOGY"], x, row["INITIAL_EVIDENCE"].strip()


def none_value(d):
    return [] if d["data_type"] == "multi_choice" else 0


def train(fmap, severity):
    n, age, sex, counts = {}, {}, {}, {k: {} for k in fmap if k not in ("AGE", "SEX")}
    for a, s, c, x, _ in patients("train", fmap):
        n[c] = n.get(c, 0) + 1
        age.setdefault(c, [0] * 8)[bisect_right(AGE_EDGES, a)] += 1
        sex.setdefault(c, [0, 0])["FM".index(s)] += 1
        for k, v in x.items():
            t = counts[k]
            t[None, c] = t.get((None, c), 0) + 1
            if fmap[k]["data_type"] != "binary":
                for one in v if isinstance(v, list) else [str(v)]:
                    t[one, c] = t.get((one, c), 0) + 1
    classes = sorted(n)
    out = {}
    for k, t in counts.items():
        vals = sorted({v for v, _ in t if v is not None}, key=lambda v: int(v.split("_")[-1]))
        out[k] = {"yes": [t.get((None, c), 0) for c in classes]}
        if fmap[k]["data_type"] != "binary":
            out[k]["values"] = {v: [t.get((v, c), 0) for c in classes] for v in vals}
    return {"description": "Naive Bayes counts: age, sex, symptoms and antecedents. See code/triage.py.",
            "alpha": 1.0, "classes": classes, "severity": [severity[c] for c in classes],
            "class_counts": [n[c] for c in classes], "age": [age[c] for c in classes],
            "sex": [sex[c] for c in classes], "counts": out}


def score(rows):
    """rows: (true pathology, true DDXPlus severity 1-5, output with the 3-level severity)."""
    rows = [(c, SEVERITY_LEVEL[s], o) for c, s, o in rows]
    n = len(rows)
    severe = [(c, o) for c, s, o in rows if s == 1]
    return {"patients": n,
            "pathology": round(sum(o["pathology"] == c for c, _, o in rows) / n, 4),
            "severity": round(sum(o["severity"] == s for _, s, o in rows) / n, 4),
            "called_less_severe": round(sum(o["severity"] > s for _, s, o in rows) / n, 4),
            "severe_pathology_not_in_top3": round(sum(
                c not in [o["pathology"]] + [a["pathology"] for a in o["alternatives"][:2]]
                for c, o in severe) / max(1, len(severe)), 4)}


def test_cases(fmap, n, seed=0):
    rng = random.Random(seed)
    cases = rng.sample(list(patients("test", fmap)), n)
    for a, s, c, x, init in cases:
        pool = sorted(k for k in x if k != init and fmap[k]["data_type"] == "binary")
        yield a, s, c, x, init, rng.sample(pool, min(4, len(pool)))


def answer(d, record, k, one_value_rng=None):
    v = record.get(k, none_value(d))
    if one_value_rng and isinstance(v, list) and len(v) > 1:
        return [one_value_rng.choice(v)]
    return v


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--patients", type=int, default=3000, help="Test patients.")
    args = p.parse_args()
    t0 = time.time()
    raw = json.load(open(DATA / "feature_map.json", encoding="utf-8"))
    fmap = raw["features"]
    for d in fmap.values():
        d["_codes"] = set(d.get("values", {}).values())
    cond = json.load(open(DATA / "release_conditions.json", encoding="utf-8"))
    sev = {c["cond-name-eng"]: c["severity"] for c in cond.values()}
    model = train(fmap, sev)
    json.dump(model, open(MODEL / "triage_model.json", "w", encoding="utf-8"), ensure_ascii=False)
    m = TriageModel(model, raw)
    json.dump(m.empty_input(), open(MODEL / "input_template.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"trained on {sum(model['class_counts']):,} patients in {time.time() - t0:.0f}s", file=sys.stderr)

    cases = list(test_cases(fmap, args.patients))
    res, rows = {}, []
    for a, s, c, x, _, _ in cases:
        full = {k: x.get(k, none_value(d)) for k, d in fmap.items() if k not in ("AGE", "SEX")}
        rows.append((c, sev[c], m.predict({**full, "AGE": a, "SEX": s})))
    res["all_features_known"] = score(rows)
    for name, start, one in (("start_1_symptom", 1, False), ("start_5_symptoms", 5, False),
                             ("start_1_symptom_user_names_one_location", 1, True)):
        rng = random.Random(1) if one else None
        xs = [{"AGE": a, "SEX": s, **{k: 1 for k in [init] + extra[:start - 1]}} for a, s, _, _, init, extra in cases]
        res[name] = {}
        for q in range(11):
            outs = [m.predict(x) for x in xs]
            if q in (0, 1, 3, 5, 10):
                res[name][f"after_{q}_questions"] = score([(c[2], sev[c[2]], o) for c, o in zip(cases, outs)])
            for x, o, c in zip(xs, outs, cases):
                if o["next_symptom"]:
                    k = o["next_symptom"]
                    x[k] = answer(fmap[k], c[3], k, rng)
        print(name, {q: (v["pathology"], v["severity"]) for q, v in res[name].items()}, file=sys.stderr)
    print("all known", res["all_features_known"], file=sys.stderr)
    json.dump(res, open(MODEL / "triage_metrics.json", "w"), indent=1)
    print(f"done in {time.time() - t0:.0f}s", file=sys.stderr)


if __name__ == "__main__":
    main()
