#!/usr/bin/env python3
"""Triage model: a map of all features in, one result out.

Input   a map with one entry per feature (data/feature_map.json lists all 225):
          binary         1 = yes, 0 = no, null = unknown
          scale_0_10     0 to 10, null = unknown
          choice         a value name, 0 = none, null = unknown
          multi_choice   a list of value names, [] = none, null = unknown
          AGE            years;  SEX  "M" or "F";  null = unknown
        A missing key counts as null. Keys can be our names ("dyspn") or tree
        names ("dyspnea {intensity: significant}"). Values can also be V_ codes.

Output  {"pathology", "severity", "probability", "next_symptom", "alternatives"}
        severity: 1 = severe, 2 = moderate, 3 = mild (DDXPlus 1-2, 3-4 and 5).
        next_symptom: the key with the highest information gain over the 5 most
        likely pathologies, or null. feature_map.json gives its question and values.

A null feature is not used in the calculation. It does not count as 0.

  from triage import TriageModel
  m = TriageModel.load()
  m.predict({"AGE": 34, "SEX": "F", "fievre": 1, "toux": 1, "dyspn": 1})

  python3 code/triage.py model/example_input.json
  python3 code/triage.py --interactive
"""

import argparse
import json
import math
import sys
from bisect import bisect_right
from difflib import get_close_matches
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGE_EDGES = [1, 5, 15, 30, 45, 60, 75]
TOP_K = 5
# DDXPlus severity (1 = most severe ... 5) -> output level: 1 = severe, 2 = moderate, 3 = mild
SEVERITY_LEVEL = {1: 1, 2: 1, 3: 2, 4: 2, 5: 3}


def entropy(ps):
    return -sum(p * math.log2(p) for p in ps if p > 0)


class TriageModel:
    def __init__(self, model, feature_map):
        self.classes, self.severity = model["classes"], model["severity"]
        self.n, self.a = model["class_counts"], model["alpha"]
        self.age, self.sex, self.counts = model["age"], model["sex"], model["counts"]
        self.features = feature_map["features"]
        self.by_tree = {f["tree"]: k for k, f in self.features.items()}
        self.C = range(len(self.classes))
        total = sum(self.n)
        self.log_prior = [math.log(x / total) for x in self.n]
        self._cache = {}

    @classmethod
    def load(cls, model=ROOT / "model" / "triage_model.json", feature_map=ROOT / "data" / "feature_map.json"):
        with open(model, encoding="utf-8") as f, open(feature_map, encoding="utf-8") as g:
            return cls(json.load(f), json.load(g))

    # ------------------------------------------------------------ input
    def empty_input(self):
        return {k: None for k in self.features}

    def clean(self, given):
        """Check the input. Return the full map: our key names, V_ codes, None for unknown."""
        x = self.empty_input()
        for k, v in given.items():
            key = k if k in self.features else self.by_tree.get(k)
            if key is None:
                near = get_close_matches(k, [*self.features, *self.by_tree], 3)
                raise ValueError(f"Unknown feature {k!r}." + (f" Did you mean {near}?" if near else ""))
            x[key] = self._value(key, v)
        for k, f in self.features.items():        # a given detail means its parent symptom is present
            p = f.get("parent")
            if p and x[k]:
                if x[p] == 0:
                    raise ValueError(f"{k!r} has a value but its parent {p!r} is 0.")
                x[p] = 1
        return x

    def _value(self, key, v):
        f = self.features[key]
        t = f["data_type"]
        if v is None:
            return None
        if t == "number":
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 130:
                raise ValueError(f"{key} must be a number of years or null, not {v!r}.")
            return v
        if t == "sex":
            if v not in ("M", "F"):
                raise ValueError(f"{key} must be 'M', 'F' or null, not {v!r}.")
            return v
        if t == "binary":
            if not isinstance(v, (bool, int)) or v not in (0, 1):
                raise ValueError(f"{key} must be 1, 0 or null, not {v!r}.")
            return int(v)
        if t == "scale_0_10":
            if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 10:
                raise ValueError(f"{key} must be a whole number from 0 to 10 or null, not {v!r}.")
            return str(v) if v else 0
        if t == "choice":
            return 0 if type(v) is int and v == 0 else self._code(key, v)
        if not isinstance(v, (list, tuple)):
            raise ValueError(f"{key} must be a list of values or null, not {v!r}.")
        return list(dict.fromkeys(self._code(key, i) for i in v))

    def _code(self, key, v):
        values = self.features[key]["values"]
        if not isinstance(v, str):
            raise ValueError(f"{key} needs a value name, not {v!r}.")
        if v in values:
            return values[v]
        if v in values.values():
            return v
        raise ValueError(f"{key}: unknown value {v!r}. Closest: {get_close_matches(str(v), values, 3)}.")

    # ------------------------------------------------------------ probabilities
    def p_yes(self, key, value=None):
        """P(value | pathology), or P(value | pathology, parent present) for a detail."""
        if (key, value) in self._cache:
            return self._cache[key, value]
        c, p = self.counts[key], self.features[key].get("parent")
        base = self.counts[p]["yes"] if p else self.n
        num = c["yes"] if value is None else c["values"].get(value) or [0] * len(self.n)
        # a choice has one outcome per value plus "none"; other features have two outcomes
        k = len(self.features[key]["values"]) + 1 if self.features[key]["data_type"] in ("choice", "scale_0_10") else 2
        out = self._cache[key, value] = [(num[i] + self.a) / (base[i] + k * self.a) for i in self.C]
        return out

    def p_none(self, key):
        """P(no value | pathology[, parent present]) for choice, scale and multi_choice."""
        c, p = self.counts[key], self.features[key].get("parent")
        base = self.counts[p]["yes"] if p else self.n
        return [(base[i] - c["yes"][i] + self.a) / (base[i] + 2 * self.a) for i in self.C]

    def posterior(self, x):
        s = list(self.log_prior)

        def add(ps):
            for i in self.C:
                s[i] += math.log(ps[i])
        if x["AGE"] is not None:
            g = bisect_right(AGE_EDGES, x["AGE"])
            add([(self.age[i][g] + self.a) / (self.n[i] + 8 * self.a) for i in self.C])
        if x["SEX"] is not None:
            add([(self.sex[i]["FM".index(x["SEX"])] + self.a) / (self.n[i] + 2 * self.a) for i in self.C])
        for k, v in x.items():
            if v is None or k in ("AGE", "SEX"):
                continue
            f = self.features[k]
            if f.get("parent") and x[f["parent"]] != 1:
                continue                              # "no pain" already says there is no location
            if f["data_type"] == "binary":
                ps = self.p_yes(k)
                add(ps if v else [1 - p for p in ps])
            elif not v:
                add(self.p_none(k))
            elif isinstance(v, list):
                # values that are not in the list stay unknown: users rarely list everything
                for one in v:
                    add(self.p_yes(k, one))
            else:
                add(self.p_yes(k, v))
        m = max(s)
        e = [math.exp(t - m) for t in s]
        z = sum(e)
        return [t / z for t in e]

    # ------------------------------------------------------------ next question
    def _gain(self, key, top, q, h0):
        f = self.features[key]

        def split(outcomes):
            h = 0
            for ps in outcomes:
                joint = [qi * ps[i] for qi, i in zip(q, top)]
                t = sum(joint)
                if t > 0:
                    h += t * entropy([j / t for j in joint])
            return h0 - h
        if f["data_type"] == "binary":
            ps = self.p_yes(key)
            return split([ps, [1 - p for p in ps]])
        seen = self.counts[key]["values"]
        if f["data_type"] == "multi_choice":          # the best single value: a lower bound for the question
            return max(split([ps, [1 - p for p in ps]]) for ps in (self.p_yes(key, v) for v in seen))
        ps = [self.p_yes(key, v) for v in seen]
        rest = [max(0.0, 1 - sum(p[i] for p in ps)) for i in self.C]
        return split([*ps, rest])

    def next_symptom(self, x, post, asked=()):
        top = sorted(self.C, key=lambda i: -post[i])[:TOP_K]
        z = sum(post[i] for i in top)
        q = [post[i] / z for i in top]
        h0, best = entropy(q), None
        for k, f in self.features.items():
            if k in ("AGE", "SEX") or x[k] is not None or k in asked:
                continue
            if f.get("parent") and x[f["parent"]] != 1:
                continue
            g = self._gain(k, top, q, h0)
            if best is None or g > best[0]:
                best = (g, k)
        if best is None:
            return None
        g, k = best
        f = self.features[k]
        out = {"key": k, "tree": f["tree"], "question": f["question"], "data_type": f["data_type"],
               "information_gain": round(max(g, 0.0), 4)}
        if f["data_type"] in ("choice", "multi_choice"):
            seen = self.counts[k]["values"]
            out["values"] = [name for name, code in f["values"].items() if code in seen]
        return out

    def predict(self, features, asked=(), alternatives=4):
        """features: the input map. asked: keys the user answered "I don't know" to (do not ask again).

        Returns pathology, severity (1 = severe, 2 = moderate, 3 = mild), probability,
        next_symptom (a key, or None) and the next pathologies in alternatives."""
        r = self.predict_detailed(features, asked, alternatives)
        return {**r, "next_symptom": r["next_symptom"] and r["next_symptom"]["key"]}

    def predict_detailed(self, features, asked=(), alternatives=4):
        """As predict(), but next_symptom also has its question, type, values and information gain."""
        x = self.clean(features)
        asked = {k if k in self.features else self.by_tree.get(k) for k in asked}
        post = self.posterior(x)
        rows = [{"pathology": self.classes[i], "severity": SEVERITY_LEVEL[self.severity[i]], "probability": round(post[i], 4)}
                for i in sorted(self.C, key=lambda i: -post[i])[:alternatives + 1]]
        return {**rows[0], "next_symptom": self.next_symptom(x, post, asked), "alternatives": rows[1:]}


def interactive(m):
    x, asked = m.empty_input(), set()
    print("Press Enter for 'I don't know', q to stop.")
    for k, cast in (("AGE", int), ("SEX", str.upper)):
        r = input(m.features[k]["question"] + " ").strip()
        x[k] = cast(r) if r else None
    print("Known features (example: fievre toux dyspn):")
    for k in input("> ").split():
        x[k] = 1
    while True:
        r = m.predict_detailed(x, asked)
        print(f"\n  {r['pathology']}  severity {r['severity']}  probability {r['probability']:.1%}")
        for a in r["alternatives"]:
            print(f"    {a['pathology']}  severity {a['severity']}  {a['probability']:.1%}")
        q = r["next_symptom"]
        if q is None:
            return
        hint = {"binary": "1/0", "scale_0_10": "0-10"}.get(q["data_type"], "names separated by ;  or 0 for none")
        if "values" in q:
            print("  values:", "; ".join(q["values"]))
        while True:
            a = input(f"  {q['question']} [{hint}] ").strip()
            if a == "q":
                return
            try:
                if not a:
                    asked.add(q["key"])
                    break
                if q["data_type"] == "multi_choice":
                    v = [] if a == "0" else [p.strip() for p in a.split(";")]
                else:
                    v = int(a) if a.isdigit() else a
                m.clean({**x, q["key"]: v})
                x[q["key"]] = v
                break
            except ValueError as e:
                print("  ", e)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input", nargs="?", help="JSON file with the feature map, or - for standard input.")
    p.add_argument("--interactive", action="store_true")
    args = p.parse_args()
    m = TriageModel.load()
    if args.interactive:
        return interactive(m)
    if not args.input:
        p.error("give a JSON file, or --interactive")
    text = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
    try:
        print(json.dumps(m.predict(json.loads(text)), ensure_ascii=False, indent=2))
    except ValueError as e:
        sys.exit(f"Input error: {e}")


if __name__ == "__main__":
    main()
