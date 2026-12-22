#!/usr/bin/env python3
"""Bernoulli Naive Bayes for DDXPlus symptoms, with information-gain questions.

Answers are a dict {feature: 1 | 0 | None}:
  1    the user has the symptom
  0    the user said no
  None unknown ("I don't know"). With unknown="zero" (the default) it is
       treated exactly like 0, as in the training data, where a symptom that
       is not listed means the patient does not have it. A feature that is
       missing from the dict is also treated as 0. Any feature in the dict
       (even with None) counts as asked and is not suggested again.

Feature names are the standardized names from evidence_code_to_symptom_name.json.
A categorical or multi-choice answer is one feature per value:
  "dyspn"                              shortness of breath
  "douleurxx_endroitducorps_@_V_29"    pain location = lower chest
  "douleurxx_intens_@_7"               pain intensity = 7

Use as a library:
  from nb import NaiveBayesTriage
  m = NaiveBayesTriage.load("model/naive_bayes_model.json")
  m.predict({"dyspn": 1, "fievre": 1, "toux": 0}, top=5)
  m.next_questions({"dyspn": 1, "fievre": 1, "toux": 0}, top_k=5, n=3)

Or from the command line:
  python3 code/nb.py --yes dyspn fievre --no toux
  python3 code/nb.py --interactive --yes dyspn
"""

import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = ROOT / "model" / "naive_bayes_model.json"


def _entropy(ps):
    return -sum(p * math.log2(p) for p in ps if p > 0)


class NaiveBayesTriage:
    def __init__(self, model):
        self.classes = model["classes"]
        self.severity = model["severity"]
        self.features = model["features"]
        self.index = {f["name"]: i for i, f in enumerate(self.features)}
        self.theta = model["theta"]                      # theta[c][i] = P(feature i = 1 | class c)
        self.log_prior = [math.log(p) for p in model["prior"]]
        self.log_p = [[math.log(t) for t in row] for row in self.theta]
        self.log_q = [[math.log(1 - t) for t in row] for row in self.theta]
        # Score when every feature is 0; a "yes" then adds log p - log(1 - p).
        self.base = [lp + sum(row) for lp, row in zip(self.log_prior, self.log_q)]
        self.delta = [[p - q for p, q in zip(rp, rq)] for rp, rq in zip(self.log_p, self.log_q)]

    @classmethod
    def load(cls, path=DEFAULT_MODEL):
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f))

    def _check(self, answers):
        unknown = [k for k in answers if k not in self.index]
        if unknown:
            raise KeyError(f"Unknown feature names: {unknown}. See model/symptom_vocabulary.csv.")
        bad = {k: v for k, v in answers.items() if v not in (0, 1, None)}
        if bad:
            raise ValueError(f"Answers must be 1, 0 or None: {bad}")

    def _posterior(self, answers, unknown="zero"):
        self._check(answers)
        n = len(self.classes)
        if unknown == "zero":
            s = list(self.base)
            for k, v in answers.items():
                if v == 1:
                    i = self.index[k]
                    for c in range(n):
                        s[c] += self.delta[c][i]
        elif unknown == "skip":
            # Alternative: use only the answered features; unknowns do not count.
            s = list(self.log_prior)
            for k, v in answers.items():
                if v is not None:
                    i = self.index[k]
                    table = self.log_p if v == 1 else self.log_q
                    for c in range(n):
                        s[c] += table[c][i]
        else:
            raise ValueError("unknown must be 'zero' or 'skip'")
        m = max(s)
        e = [math.exp(x - m) for x in s]
        z = sum(e)
        return [x / z for x in e]

    def predict(self, answers, top=5, unknown="zero"):
        """Return the most likely pathologies, each with its probability and severity (1 = most severe)."""
        post = self._posterior(answers, unknown)
        order = sorted(range(len(post)), key=lambda c: -post[c])[:top]
        return [{"pathology": self.classes[c], "probability": round(post[c], 4),
                 "severity": self.severity[c]} for c in order]

    def next_questions(self, answers, top_k=5, n=3, unknown="zero"):
        """Rank the questions not yet answered by information gain over the top_k pathologies.

        The probabilities of the top_k pathologies are renormalized to sum to 1.
        For each candidate feature, information gain = H(top_k) minus the expected
        entropy after the user answers yes or no. A follow-up question (for
        example pain location) is only a candidate once its parent question
        (pain) is answered 1. A categorical question that already has a value is
        not asked again.
        """
        post = self._posterior(answers, unknown)
        top = sorted(range(len(post)), key=lambda c: -post[c])[:top_k]
        z = sum(post[c] for c in top)
        q = [post[c] / z for c in top]
        h0 = _entropy(q)
        answered_categorical = {self.features[self.index[k]]["evidence"] for k, v in answers.items()
                                if v == 1 and self.features[self.index[k]]["data_type"] == "C"}
        ranked = []
        for i, f in enumerate(self.features):
            if f["name"] in answers:          # already asked (1, 0, or None = "don't know")
                continue
            if f["parent"] and answers.get(f["parent"]) != 1:
                continue
            if f["data_type"] == "C" and f["evidence"] in answered_categorical:
                continue
            py_c = [qc * self.theta[c][i] for qc, c in zip(q, top)]
            py = sum(py_c)
            pn_c = [qc - y for qc, y in zip(q, py_c)]
            pn = 1 - py
            gain = h0 - (py * _entropy([y / py for y in py_c]) + pn * _entropy([x / pn for x in pn_c]))
            ranked.append((gain, i, py))
        ranked.sort(key=lambda t: -t[0])
        return [{"feature": self.features[i]["name"], "ask": self.features[i]["prompt"],
                 "information_gain": round(g, 4), "p_yes": round(py, 3)} for g, i, py in ranked[:n]]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    p.add_argument("--yes", nargs="*", default=[], help="Features the user has (value 1).")
    p.add_argument("--no", nargs="*", default=[], help="Features the user does not have (value 0).")
    p.add_argument("--top", type=int, default=5, help="Pathologies to show.")
    p.add_argument("--top-k", type=int, default=5, help="Pathologies used for information gain.")
    p.add_argument("--unknown", choices=["zero", "skip"], default="zero")
    p.add_argument("--interactive", action="store_true", help="Ask the best question in a loop (y/n/u/q).")
    args = p.parse_args()

    model = NaiveBayesTriage.load(args.model)
    answers = {k: 1 for k in args.yes}
    answers.update({k: 0 for k in args.no})

    def show():
        print("\nPrediction:")
        for r in model.predict(answers, top=args.top, unknown=args.unknown):
            print(f"  {r['probability']:6.1%}  severity {r['severity']}  {r['pathology']}")
        qs = model.next_questions(answers, top_k=args.top_k, n=3, unknown=args.unknown)
        print("Next questions:")
        for x in qs:
            print(f"  IG {x['information_gain']:.3f}  {x['feature']}: {x['ask']}")
        return qs

    while True:
        qs = show()
        if not args.interactive or not qs:
            break
        reply = input(f"\n{qs[0]['ask']} [y/n/u=unknown/q] ").strip().lower()
        if reply.startswith("q"):
            break
        answers[qs[0]["feature"]] = 1 if reply.startswith("y") else 0 if reply.startswith("n") else None


if __name__ == "__main__":
    main()
