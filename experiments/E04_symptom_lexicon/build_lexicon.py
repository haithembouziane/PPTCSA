#!/usr/bin/env python3
"""Build and validate the multilingual symptom lexicon.

Inputs (hand-written, reviewed by people):
  experiments/E04_symptom_lexicon/source/keys_ddxplus.yaml   forms for the 111 DDXPlus keys
  experiments/E04_symptom_lexicon/source/keys_who.yaml       forms for the 76 WHO keys
  experiments/E04_symptom_lexicon/source/values.yaml         scales, Y/N values, pain types, colours, sides
  experiments/E04_symptom_lexicon/source/body_parts.yaml     body locations
  results/symptoms/symptoms.json   the schema (keys, types, allowed values)

Outputs:
  results/lexicon/lexicon.json       one file for the matchers
  results/lexicon/lexicon_report.md  errors, warnings and form collisions

The script stops with exit code 1 if an error is found. Warnings do not stop
the build. A collision is one normalized form that points to two different
entries. Direct match and fuzzy match cannot separate these entries without
context, so review each collision.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_DEFAULT = Path(__file__).resolve().parent / "source"
LEX_DIR = SOURCE_DEFAULT
SCHEMA = PROJECT_ROOT / "results/symptoms/symptoms.json"
OUT_DIR = PROJECT_ROOT / "results/lexicon"

LANGS = ["en", "fr", "ar", "dz_ar", "dz_lat"]
LOCATION_KEYS = [
    "douleurxx_endroitducorps",
    "douleurxx_irrad",
    "lesions_peau_endroitducorps",
    "oedeme_endroitducorps",
]
DEFAULT_CODES = {"V_11", "V_123"}  # NA, nowhere: defaults, no forms needed
CODE_RE = re.compile(r"\((V_\d+)\)\s*$")

AR_DIACRITICS = re.compile(r"[ً-ْٰـ]")
AR_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي",
                        "ة": "ه", "ؤ": "و", "ئ": "ي"})


def normalize(text: str) -> str:
    """Normalize a form for comparison only. Stored forms keep their spelling."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = text.replace("’", "'").replace("œ", "oe")
    text = AR_DIACRITICS.sub("", text).translate(AR_MAP)
    text = "".join(c for c in unicodedata.normalize("NFD", text)
                   if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", text).strip()


def load_yaml(name: str) -> dict:
    with open(LEX_DIR / name, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def as_list(value) -> list[str]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def clean_forms(entry: dict, where: str, report: "Report") -> dict[str, list[str]]:
    """Return the language blocks of an entry, deduplicated, in LANGS order."""
    forms = {}
    for lang in LANGS:
        raw = entry.get(lang)
        if not raw:
            report.warn(f"{where}: no `{lang}` forms")
            forms[lang] = []
            continue
        seen, out = set(), []
        for form in raw:
            if not isinstance(form, str):
                report.error(f"{where}: `{lang}` form {form!r} is not a string")
                continue
            form = form.strip()
            key = normalize(form)
            if key and key not in seen:
                seen.add(key)
                out.append(form)
        forms[lang] = out
    extra = set(entry) - set(LANGS) - {"label", "dataset_en", "L", "R", "any",
                                       "generic", "symptoms", "negated"}
    if extra:
        report.error(f"{where}: unknown fields {sorted(extra)}")
    return forms


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def allowed_codes(schema: dict) -> dict[str, set[str]]:
    out = {}
    for key, spec in schema.items():
        codes = set()
        for value in spec["values"]:
            m = CODE_RE.search(value)
            codes.add(m.group(1) if m else value)
        out[key] = codes
    return out


def build(report: Report) -> dict:
    schema = json.load(open(SCHEMA, encoding="utf-8"))
    allowed = allowed_codes(schema)

    # ---- keys -------------------------------------------------------------
    key_src = {}
    for name in ("keys_ddxplus.yaml", "keys_who.yaml"):
        for key, entry in load_yaml(name).items():
            if key in key_src:
                report.error(f"key `{key}` is defined twice")
            key_src[key] = (name, entry)

    for key in sorted(set(schema) - set(key_src)):
        report.error(f"schema key `{key}` has no lexicon entry")
    for key in sorted(set(key_src) - set(schema)):
        report.error(f"lexicon key `{key}` is not in the schema")

    keys = {}
    for key in schema:
        if key not in key_src:
            continue
        name, entry = key_src[key]
        spec = schema[key]
        keys[key] = {
            "type": spec["type"],
            "source": spec.get("source", "DDXPlus"),
            "evidence_code": spec.get("evidence_code"),
            "label_en": entry.get("label", key),
            "question_en": spec.get("question_en"),
            "forms": clean_forms(entry, f"{name}:{key}", report),
        }
        if "negated" in entry:  # phrases that mean the answer "no"
            keys[key]["negated_forms"] = clean_forms(
                entry["negated"], f"{name}:{key}:negated", report)

    values_src = load_yaml("values.yaml")

    # ---- scales -----------------------------------------------------------
    buckets = values_src["buckets"]
    numeric_c = {k for k, s in schema.items()
                 if s["type"] == "C" and s["values"] and s["values"][0].isdigit()}
    scales = {}
    covered = set()
    for family, spec in values_src["scale_families"].items():
        for sym in spec["symptoms"]:
            if sym not in numeric_c:
                report.error(f"scale `{family}`: `{sym}` is not a numeric C key")
            if sym in covered:
                report.error(f"scale: `{sym}` is in two families")
            covered.add(sym)
        scales[family] = {
            "symptoms": spec["symptoms"],
            "buckets": {b: clean_forms(spec[b], f"scale:{family}:{b}", report)
                        for b in buckets},
        }
    for sym in sorted(numeric_c - covered):
        report.error(f"numeric C key `{sym}` has no scale family")

    # ---- per-symptom values (Y/N) ----------------------------------------
    symptom_values = {}
    for sym, codes in values_src["symptom_values"].items():
        if sym not in schema:
            report.error(f"symptom_values: `{sym}` is not in the schema")
            continue
        symptom_values[sym] = {}
        for code, entry in codes.items():
            if code not in allowed[sym]:
                report.error(f"symptom_values: {code} is not allowed for `{sym}`")
            symptom_values[sym][code] = clean_forms(entry, f"symptom_values:{sym}:{code}", report)
        missing = allowed[sym] - set(codes)
        if missing:
            report.warn(f"symptom_values: `{sym}` has no forms for {sorted(missing)}")

    # ---- labelled values (pain type, colour) ------------------------------
    values = {}
    for code, entry in values_src["values"].items():
        owners = [k for k, c in allowed.items() if code in c]
        if not owners:
            report.error(f"values: {code} is not an allowed value of any key")
        values[code] = {
            "dataset_en": entry.get("dataset_en"),
            "label_en": entry.get("label"),
            "symptoms": owners,
            "forms": clean_forms(entry, f"values:{code}", report),
        }
    for sym in ("douleurxx_carac", "lesions_peau_couleur"):
        for code in sorted(allowed[sym] - DEFAULT_CODES - set(values)):
            report.error(f"values: `{sym}` value {code} has no forms")

    sides = {s: clean_forms(e, f"sides:{s}", report)
             for s, e in values_src["sides"].items()}

    # ---- body parts -------------------------------------------------------
    location_codes = set().union(*(allowed[k] for k in LOCATION_KEYS)) - DEFAULT_CODES
    body_parts = {}
    specific_cover = set()
    for part, entry in load_yaml("body_parts.yaml").items():
        codes = {s: as_list(entry.get(s)) for s in ("L", "R", "any")}
        if not codes["any"]:
            codes["any"] = codes["L"] + codes["R"]
        all_codes = set(codes["L"] + codes["R"] + codes["any"])
        if not all_codes:
            report.error(f"body_parts:{part}: no code")
        for code in sorted(all_codes - location_codes):
            report.error(f"body_parts:{part}: {code} is not a location value")
        if not entry.get("generic"):
            specific_cover |= all_codes
        body_parts[part] = {
            "generic": bool(entry.get("generic")),
            "dataset_en": entry.get("dataset_en"),
            "codes": {s: c for s, c in codes.items() if c},
            "forms": clean_forms(entry, f"body_parts:{part}", report),
        }
    for code in sorted(location_codes - specific_cover):
        report.error(f"body_parts: location value {code} has no specific part")

    return {
        "meta": {
            "status": "draft - dz_ar and dz_lat need native review",
            "languages": LANGS,
            "buckets": buckets,
            "default_codes": sorted(DEFAULT_CODES),
            "location_keys": LOCATION_KEYS,
            "normalization": "compare forms with experiments/E04_symptom_lexicon/build_lexicon.py:normalize",
        },
        "keys": keys,
        "scales": scales,
        "symptom_values": symptom_values,
        "values": values,
        "body_parts": body_parts,
        "sides": sides,
    }


def collisions(lex: dict) -> dict[str, list[tuple[str, list[str]]]]:
    """Find normalized forms shared by two or more entries, per namespace."""
    spaces: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))

    def add(space: str, owner: str, forms: dict[str, list[str]]) -> None:
        for lang, items in forms.items():
            for form in items:
                spaces[space][normalize(form)].add(owner)

    for key, e in lex["keys"].items():
        add("keys", key, e["forms"])
        add("keys", f"{key} (negated)", e.get("negated_forms", {}))
    for code, e in lex["values"].items():
        add("values", code, e["forms"])
    for part, e in lex["body_parts"].items():
        add("body_parts", part, e["forms"])
    for fam, e in lex["scales"].items():
        for bucket, forms in e["buckets"].items():
            add(f"scale:{fam}", bucket, forms)

    out = {}
    for space, table in spaces.items():
        hits = sorted((f, sorted(o)) for f, o in table.items() if len(o) > 1)
        if hits:
            out[space] = hits
    return out


def nested_forms(lex: dict) -> dict[tuple[str, str], list[tuple[str, str]]]:
    """Find key forms that occur as whole words inside a form of another key.

    Example: `nrejja3` (vo_violent) is inside `nrejja3 dem` (vo_sg).
    A direct matcher that does not use longest-match finds both keys.
    Some pairs are correct (chest pain at rest also means pain).
    """
    forms = sorted({(normalize(f), k) for k, e in lex["keys"].items()
                    for items in e["forms"].values() for f in items})
    out: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    for short, k_short in forms:
        pattern = re.compile(r"(?<!\w)" + re.escape(short) + r"(?!\w)")
        for long, k_long in forms:
            if k_short != k_long and short != long and pattern.search(long):
                out[(k_short, k_long)].append((short, long))
    return dict(sorted(out.items()))


def write_report(path: Path, lex: dict, report: Report, coll: dict,
                 nested: dict) -> None:
    n_forms = sum(len(v) for e in lex["keys"].values() for v in e["forms"].values())
    per_lang = {lang: sum(len(e["forms"][lang]) for e in lex["keys"].values())
                for lang in LANGS}
    lines = [
        "# Lexicon build report",
        "",
        f"- Keys: {len(lex['keys'])}",
        f"- Key forms: {n_forms} " + str(per_lang),
        f"- Labelled values: {len(lex['values'])}",
        f"- Body parts: {len(lex['body_parts'])}",
        f"- Errors: {len(report.errors)}",
        f"- Warnings: {len(report.warnings)}",
        "",
        "## Errors", "",
        *(f"- {e}" for e in report.errors or ["none"]),
        "", "## Warnings", "",
        *(f"- {w}" for w in report.warnings or ["none"]),
        "", "## Collisions",
        "",
        "One normalized form points to two or more entries. Check each one.",
        "Some collisions are correct (the same word has two meanings).",
        "",
    ]
    for space, hits in coll.items():
        lines += [f"### {space} ({len(hits)})", ""]
        lines += [f"- `{f}` -> {', '.join(o)}" for f, o in hits]
        lines.append("")
    lines += [
        f"## Nested key forms ({len(nested)} key pairs)", "",
        "A form of key A is a whole-word part of a form of key B.",
        "Mark each pair: `implies` (B also means A, keep both),",
        "or `conflict` (the matcher must keep only B, with longest-match).", "",
    ]
    for (k_short, k_long), pairs in nested.items():
        shown = "; ".join(f"`{s}` in `{l}`" for s, l in pairs[:3])
        more = f" (+{len(pairs) - 3})" if len(pairs) > 3 else ""
        lines.append(f"- {k_short} -> {k_long}: {shown}{more}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--source-dir", type=Path, default=None,
                        help="folder with the YAML sources (default: %s)" % SOURCE_DEFAULT)
    args = parser.parse_args()
    global LEX_DIR
    LEX_DIR = args.source_dir or SOURCE_DEFAULT

    report = Report()
    lex = build(report)
    coll = collisions(lex)
    nested = nested_forms(lex)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    write_report(args.out_dir / "lexicon_report.md", lex, report, coll, nested)
    if report.errors:
        print(f"{len(report.errors)} errors. See {args.out_dir / 'lexicon_report.md'}")
        for e in report.errors:
            print("  ERROR", e)
        return 1
    with open(args.out_dir / "lexicon.json", "w", encoding="utf-8") as fh:
        json.dump(lex, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    n_coll = sum(len(h) for h in coll.values())
    print(f"OK: {len(lex['keys'])} keys, {len(lex['body_parts'])} body parts, "
          f"{len(report.warnings)} warnings, {n_coll} collisions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
