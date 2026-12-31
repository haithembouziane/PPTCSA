#!/usr/bin/env python3
"""Compare four models on the same tests.

Models
  nb          Bernoulli Naive Bayes, symptoms only (the current model)
  nb_agesex   Naive Bayes + age group and sex
  logreg      multinomial logistic regression, trained on masked patients
  lgbm        LightGBM gradient-boosted trees, trained on masked patients

Inputs for every model: features answered yes, features answered no, age group, sex.
Logistic regression and LightGBM get two columns per feature (yes, no) plus
age group (one-hot) and sex. Naive Bayes uses unknown="skip" (only answered
features count), except in the "all known" test, where it uses "zero".

Masked training ("hide symptoms at random"): each training patient keeps the
initial evidence plus a random number k of its other features (k uniform
from 0 to all), plus the parent of any kept follow-up feature. It also gets
0-10 explicit "no" answers, picked from features that are common (>10%) in
the pathologies of its differential diagnosis. This copies what a user
gives at the start and what the question loop asks.

Tests (on the test set, the same patients for every model)
  all_known       every feature of the patient is known
  known_5         initial evidence + 4 random yes/no symptoms
  known_1         initial evidence only
  loop_from_1     start from known_1, ask 10 questions
  loop_from_5     start from known_5, ask 10 questions
The loops use Naive Bayes + age/sex information gain (top 5, skip mode) to pick
each question, so every model sees the same questions and answers.

Needs numpy, scipy, scikit-learn and lightgbm (.venv in this folder).
  .venv/bin/python code/compare_models.py
"""

import argparse
import csv
import json
import random
import re
import sys
import time
from pathlib import Path

import numpy as np
import scipy.sparse as sp

sys.path.insert(0, str(Path(__file__).resolve().parent))
from train import SEP, build_features, load_json, parse_list  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MODEL_DIR = ROOT / "model"
AGE_EDGES = [1, 5, 15, 30, 45, 60, 75]   # groups: <1, 1-4, 5-14, 15-29, 30-44, 45-59, 60-74, 75+
N_AGE = len(AGE_EDGES) + 1
DIFF_RE = re.compile(r"\['([^']*)', ")
T0 = time.time()


def log(msg):
    print(f"[{time.time() - T0:5.0f}s] {msg}", file=sys.stderr, flush=True)


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--lgbm-rows", type=int, default=300_000, help="Masked training rows for LightGBM.")
    p.add_argument("--lgbm-rounds", type=int, default=400)
    p.add_argument("--logreg-c", type=float, default=1.0)
    p.add_argument("--loop-patients", type=int, default=1000)
    p.add_argument("--loop-questions", type=int, default=10)
    p.add_argument("--seed", type=int, default=0)
    return p.parse_args()


# ---------------------------------------------------------------- data
def load_split(path, fidx, defaults, cidx, with_diff=False):
    y, pos, init, age, sex, diff = [], [], [], [], [], []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            feats = set()
            for tok in parse_list(row["EVIDENCES"]):
                name, s, value = tok.partition(SEP)
                if s and defaults.get(name) == value:
                    continue
                feats.add(fidx[tok])
            y.append(cidx[row["PATHOLOGY"]])
            pos.append(sorted(feats))
            init.append(fidx[row["INITIAL_EVIDENCE"].strip()])
            a = int(row["AGE"])
            age.append(int(np.searchsorted(AGE_EDGES, a, side="right")))
            sex.append(1 if row["SEX"] == "M" else 0)
            if with_diff:
                diff.append([cidx[n] for n in DIFF_RE.findall(row["DIFFERENTIAL_DIAGNOSIS"])])
    return {"y": np.array(y), "pos": pos, "init": init, "age": np.array(age), "sex": np.array(sex),
            "diff": diff}


def csr(lists, n_cols):
    indptr = np.zeros(len(lists) + 1, dtype=np.int64)
    indptr[1:] = np.cumsum([len(l) for l in lists])
    indices = np.fromiter((i for l in lists for i in l), dtype=np.int32, count=int(indptr[-1]))
    return sp.csr_matrix((np.ones(len(indices), dtype=np.float32), indices, indptr), shape=(len(lists), n_cols))


def disc_X(yes, no, age, sex, F):
    a = sp.csr_matrix((np.ones(len(age), dtype=np.float32), (np.arange(len(age)), age)), shape=(len(age), N_AGE))
    s = sp.csr_matrix(sex.astype(np.float32)[:, None])
    return sp.hstack([csr(yes, F), csr(no, F), a, s], format="csr")


# ---------------------------------------------------------------- Naive Bayes
class NB:
    def __init__(self, train, C, F, use_agesex, alpha=1.0):
        y = train["y"]
        n = np.bincount(y, minlength=C).astype(float)
        lens = np.fromiter((len(p) for p in train["pos"]), dtype=np.int64)
        flat = np.fromiter((i for p in train["pos"] for i in p), dtype=np.int64, count=int(lens.sum()))
        counts = np.bincount(np.repeat(y, lens) * F + flat, minlength=C * F).reshape(C, F)
        self.theta = (counts + alpha) / (n[:, None] + 2 * alpha)
        self.lt, self.lq = np.log(self.theta), np.log1p(-self.theta)
        self.prior = np.log(n / n.sum())
        self.use_agesex = use_agesex
        if use_agesex:
            ac = np.zeros((C, N_AGE)); np.add.at(ac, (y, train["age"]), 1)
            sc = np.zeros((C, 2)); np.add.at(sc, (y, train["sex"]), 1)
            self.la = np.log((ac + alpha) / (n[:, None] + N_AGE * alpha))
            self.ls = np.log((sc + alpha) / (n[:, None] + 2 * alpha))

    def _base(self, age, sex):
        b = np.tile(self.prior, (len(age), 1))
        if self.use_agesex:
            b += self.la[:, age].T + self.ls[:, sex].T
        return b

    def log_scores(self, yes, no, age, sex, mode="skip"):
        F = self.theta.shape[1]
        b = self._base(age, sex)
        if mode == "zero":
            return b + self.lq.sum(1) + csr(yes, F) @ (self.lt - self.lq).T
        return b + csr(yes, F) @ self.lt.T + csr(no, F) @ self.lq.T

    def proba(self, yes, no, age, sex, mode="skip"):
        s = self.log_scores(yes, no, age, sex, mode)
        s -= s.max(1, keepdims=True)
        e = np.exp(s)
        return e / e.sum(1, keepdims=True)


def make_question_picker(nb, features):
    F = len(features)
    name_idx = {f["name"]: i for i, f in enumerate(features)}
    parent = np.array([name_idx.get(f["parent"], -1) if f["parent"] else -1 for f in features])
    evid_names = sorted({f["evidence"] for f in features})
    evid = np.array([evid_names.index(f["evidence"]) for f in features])
    is_c = np.array([f["data_type"] == "C" for f in features])

    def ent(p):
        return -(np.where(p > 0, p * np.log2(np.clip(p, 1e-300, None)), 0)).sum(0)

    def pick(yes, no, age, sex):
        post = nb.proba([yes], [no], np.array([age]), np.array([sex]))[0]
        top = np.argsort(-post)[:5]
        q = post[top] / post[top].sum()
        th = nb.theta[top]                                  # 5 x F
        py_c = q[:, None] * th
        py = py_c.sum(0)
        pn_c = q[:, None] - py_c
        pn = 1 - py
        gain = ent(q[:, None]) - (py * ent(py_c / py) + pn * ent(pn_c / pn))
        ok = np.ones(F, bool)
        ok[yes] = False
        ok[no] = False
        yes_set = np.zeros(F, bool); yes_set[yes] = True
        ok &= (parent < 0) | yes_set[np.clip(parent, 0, None)]
        answered_c = np.unique(evid[yes][is_c[yes]]) if yes else np.array([], int)
        ok &= ~(is_c & np.isin(evid, answered_c))
        gain[~ok] = -1
        return int(np.argmax(gain))
    return pick, parent


# ---------------------------------------------------------------- masking
def masked_copy(d, idx, parent, cand_by_class, rng):
    yes, no = [], []
    for i in idx:
        pos, init = d["pos"][i], d["init"][i]
        others = [f for f in pos if f != init]
        keep = {init, *rng.sample(others, rng.randint(0, len(others)))}
        for f in list(keep):
            if parent[f] >= 0:
                keep.add(int(parent[f]))
        cand = set()
        for c in d["diff"][i]:
            cand |= cand_by_class[c]
        cand = [f for f in cand.difference(pos) if parent[f] < 0 or parent[f] in keep]
        m = min(rng.randint(0, 10), len(cand))
        yes.append(sorted(keep))
        no.append(sorted(rng.sample(cand, m)))
    return yes, no


# ---------------------------------------------------------------- metrics
def metrics(probs, y, severity):
    order = np.argsort(-probs, axis=1)[:, :3]
    top1 = order[:, 0] == y
    top3 = (order == y[:, None]).any(1)
    severe = severity[y] <= 2
    return {"top1": round(float(top1.mean()), 4), "top3": round(float(top3.mean()), 4),
            "top1_severity_correct": round(float((severity[order[:, 0]] == severity[y]).mean()), 4),
            "severe_missed_from_top3": round(float((~top3[severe]).mean()), 4)}


def main():
    args = parse_args()
    rng = random.Random(args.seed)
    model_json = json.load(open(MODEL_DIR / "naive_bayes_model.json"))
    features = model_json["features"]
    F = len(features)
    fidx = {f["name"]: i for i, f in enumerate(features)}
    classes = model_json["classes"]
    C = len(classes)
    cidx = {c: i for i, c in enumerate(classes)}
    severity = np.array(model_json["severity"])
    _, defaults = build_features(load_json("release_evidences.json"), load_json("evidence_code_to_symptom_name.json"))
    is_b = np.array([f["data_type"] == "B" for f in features])

    log("reading data")
    train = load_split(DATA / "release_train_patients", fidx, defaults, cidx, with_diff=True)
    val = load_split(DATA / "release_validate_patients", fidx, defaults, cidx, with_diff=True)
    test = load_split(DATA / "release_test_patients", fidx, defaults, cidx)
    log(f"train {len(train['y']):,}  validate {len(val['y']):,}  test {len(test['y']):,}")

    # ---- models
    timing = {}
    t = time.time(); nb = NB(train, C, F, use_agesex=False); timing["nb"] = time.time() - t
    t = time.time(); nb_as = NB(train, C, F, use_agesex=True); timing["nb_agesex"] = time.time() - t
    pick, parent = make_question_picker(nb_as, features)
    cand_by_class = [set(np.flatnonzero(nb.theta[c] > 0.10).tolist()) for c in range(C)]

    log("masking training patients")
    tr_yes, tr_no = masked_copy(train, range(len(train["y"])), parent, cand_by_class, rng)
    Xtr = disc_X(tr_yes, tr_no, train["age"], train["sex"], F)
    va_idx = rng.sample(range(len(val["y"])), 50_000)
    va_yes, va_no = masked_copy(val, va_idx, parent, cand_by_class, rng)
    Xva, yva = disc_X(va_yes, va_no, val["age"][va_idx], val["sex"][va_idx], F), val["y"][va_idx]
    avg_yes = np.mean([len(x) for x in tr_yes]); avg_no = np.mean([len(x) for x in tr_no])
    log(f"masked rows: mean {avg_yes:.1f} yes, {avg_no:.1f} no answers")

    from sklearn.linear_model import LogisticRegression
    log("training logistic regression")
    t = time.time()
    lr = LogisticRegression(C=args.logreg_c, max_iter=300, tol=1e-4)
    lr.fit(Xtr, train["y"])
    timing["logreg"] = time.time() - t
    log(f"logistic regression done in {timing['logreg']:.0f}s, iterations {lr.n_iter_[0]}")

    import lightgbm as lgb
    log(f"training LightGBM on {args.lgbm_rows:,} masked rows")
    t = time.time()
    sub = np.array(rng.sample(range(Xtr.shape[0]), min(args.lgbm_rows, Xtr.shape[0])))
    gbm = lgb.LGBMClassifier(objective="multiclass", n_estimators=args.lgbm_rounds, learning_rate=0.1,
                             num_leaves=31, min_child_samples=40, colsample_bytree=0.5,
                             max_bin=15, verbose=-1, n_jobs=-1)
    gbm.fit(Xtr[sub], train["y"][sub], eval_set=[(Xva, yva)],
            callbacks=[lgb.early_stopping(20, verbose=False)])
    timing["lgbm"] = time.time() - t
    log(f"LightGBM done in {timing['lgbm']:.0f}s, best round {gbm.best_iteration_}")

    def predictor(name):
        if name == "nb":
            return lambda yes, no, a, s, mode: nb.proba(yes, no, a, s, mode)
        if name == "nb_agesex":
            return lambda yes, no, a, s, mode: nb_as.proba(yes, no, a, s, mode)
        m = lr if name == "logreg" else gbm
        return lambda yes, no, a, s, mode: m.predict_proba(disc_X(yes, no, a, s, F))
    names = ["nb", "nb_agesex", "logreg", "lgbm"]
    preds = {n: predictor(n) for n in names}

    # ---- static tests
    results = {"models": names, "train_seconds": {k: round(v, 1) for k, v in timing.items()},
               "lgbm_train_rows": int(len(sub)), "lgbm_best_round": int(gbm.best_iteration_ or args.lgbm_rounds),
               "masked_training_mean_yes": round(float(avg_yes), 2), "masked_training_mean_no": round(float(avg_no), 2)}
    N = len(test["y"])
    known5 = []
    for i in range(N):
        pool = [f for f in test["pos"][i] if f != test["init"][i] and is_b[f]]
        known5.append(sorted([test["init"][i]] + rng.sample(pool, min(4, len(pool)))))
    tests = {"all_known": (test["pos"], "zero"), "known_5": (known5, "skip"),
             "known_1": ([[i] for i in test["init"]], "skip")}
    empty = [[] for _ in range(N)]
    for tname, (yes, mode) in tests.items():
        results[tname] = {}
        for n in names:
            results[tname][n] = metrics(preds[n](yes, empty, test["age"], test["sex"], mode), test["y"], severity)
        log(f"{tname}: " + "  ".join(f"{n} {results[tname][n]['top1']:.3f}" for n in names))

    # ---- question loops
    loop_idx = rng.sample(range(N), args.loop_patients)
    for lname, start in (("loop_from_1", lambda i: [test["init"][i]]), ("loop_from_5", lambda i: list(known5[i]))):
        yes = [start(i) for i in loop_idx]
        no = [[] for _ in loop_idx]
        a, s, y = test["age"][loop_idx], test["sex"][loop_idx], test["y"][loop_idx]
        pos_sets = [set(test["pos"][i]) for i in loop_idx]
        curve = {n: {} for n in names}
        for q in range(args.loop_questions + 1):
            if q in (0, 1, 3, 5, 10, args.loop_questions):
                for n in names:
                    curve[n][str(q)] = metrics(preds[n](yes, no, a, s, "skip"), y, severity)
            if q == args.loop_questions:
                break
            for j in range(len(loop_idx)):
                f = pick(yes[j], no[j], a[j], s[j])
                (yes[j] if f in pos_sets[j] else no[j]).append(f)
                yes[j].sort(); no[j].sort()
        results[lname] = curve
        log(f"{lname}: " + "  ".join(f"{n} {curve[n]['0']['top1']:.3f}->{curve[n][str(args.loop_questions)]['top1']:.3f}"
                                     for n in names))

    with open(MODEL_DIR / "comparison.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
        f.write("\n")
    import joblib
    joblib.dump(lr, MODEL_DIR / "logreg.joblib")
    gbm.booster_.save_model(str(MODEL_DIR / "lgbm.txt"))
    log("wrote model/comparison.json, model/logreg.joblib, model/lgbm.txt")


if __name__ == "__main__":
    main()
