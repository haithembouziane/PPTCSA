#!/usr/bin/env python3
"""Find the symptom keys of the lexicon in a free text.

The text can mix languages (code switching): English, French, Arabic and
Algerian Darija in Arabic or Latin script. All the forms of all the languages
are in one index, so the script does not detect the language.

Steps:
  1. Split the text and each lexicon form into words with the same function.
     Each word goes through `normalize` of experiments/E04_symptom_lexicon/build_lexicon.py (lower case,
     no accents, no Arabic diacritics). Punctuation separates words.
  2. At each word position, find the longest form (1 to 10 words) that
     starts there. An Arabic word can also match without the prefixes
     و ف ب ل ال (for example والكحة matches الكحة and كحة).
  3. If two matches overlap, keep the longer match. Thus "j'ai mal a la
     gorge" gives gorge_dlr only, not also douleurxx.

A form in the `negated_forms` of a key means the answer "no" to its question,
for example "can't pass gas" for obstipation. The match then has negated = True:
the patient does NOT have this key. Do not count it as a symptom that is present.

Fuzzy match (--fuzzy) also accepts spelling errors and Arabizi variants:
  - Arabizi folding first: 7->h, 5->kh, 9->q, 3->a, 2->a, 8->gh, sh->ch,
    ou->u, ee->i, double letters to one letter. Thus kha = k7a, skhana = s5ana.
  - Then edit distance per word: 0 edits up to 4 letters, 1 up to 7, then 2.
    The first letter must be the same. Thus "fievr" = "fievre", "main" is not "pain".
  - An exact match always wins over a fuzzy match of the same length.

Usage:
  python3 scripts/direct_match.py --text "3andi k7a w j'ai mal à la gorge"
  echo "I have a fever" | python3 scripts/direct_match.py --json
  python3 scripts/direct_match.py --fuzzy --text "3andi kha w skhana, mal a la gorj"
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments/E04_symptom_lexicon"))
from build_lexicon import normalize  # noqa: E402  (one normalization for build and match)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LEXICON = PROJECT_ROOT / "results/lexicon/lexicon.json"

# A word: letters, digits and combining marks. Python's \w does not include
# combining marks, so without them an Arabic word with diacritics is cut.
WORD_RE = re.compile(r"(?:[^\W_]|[̀-ͯؐ-ًؚ-ٰٟۖ-ۭ])+")
ARABIC_RE = re.compile(r"[؀-ۿ]")
AR_CONJ = ("و", "ف")
AR_PREP = ("ب", "ل")
AR_ARTICLE = "ال"


@dataclass
class Word:
    norm: str
    start: int
    end: int


@dataclass
class Match:
    key: str
    label_en: str
    lang: str
    form: str
    text: str
    start: int
    end: int
    fuzzy: bool = False  # True if one or more words are not an exact match
    edits: int = 0       # character edits after folding (0 for an exact match)
    negated: bool = False  # True if the form means the answer "no"


def words(text: str) -> list[Word]:
    """Split a text into normalized words and keep their character offsets."""
    out = []
    for m in WORD_RE.finditer(text):
        norm = normalize(m.group())
        if norm:
            out.append(Word(norm, m.start(), m.end()))
    return out


def variants(word: str) -> list[str]:
    """The word, then the word without Arabic prefixes (و/ف, ب/ل, ال)."""
    out = [word]
    if not ARABIC_RE.match(word):
        return out
    stems = [word]
    for prefixes in (AR_CONJ, AR_PREP):
        stems += [s[1:] for s in stems if s.startswith(prefixes) and len(s) > 3]
    stems += [s[2:] for s in stems if s.startswith(AR_ARTICLE) and len(s) > 3]
    for stem in stems[1:]:
        if stem not in out:
            out.append(stem)
    return out


# ---- fuzzy match --------------------------------------------------------
# Arabizi (Darija in Latin script) has many spellings for one word:
# k7a / kha, s5ana / skhana, 9albi / qalbi, chrab / shrab. Fold them to one
# spelling before the edit distance. A word with no letter (39) stays.
ARABIZI = [("5", "kh"), ("7", "h"), ("9", "q"), ("3", "a"), ("2", "a"),
           ("8", "gh"), ("sh", "ch"), ("ou", "u"), ("ee", "i")]


def fold(word: str) -> str:
    if ARABIC_RE.search(word) or not re.search(r"[a-z]", word):
        return word
    for a, b in ARABIZI:
        word = word.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", word)  # ka77a -> kaha


def max_edits(word: str) -> int:
    """Edits allowed for a word: none up to 4 letters, 1 up to 7, then 2."""
    n = len(word)
    return 0 if n <= 4 else 1 if n <= 7 else 2


def distance(a: str, b: str, limit: int) -> int:
    """Edit distance with transpositions; returns limit + 1 above the limit."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if (prev2 is not None and i > 1 and j > 1
                    and ca == b[j - 2] and a[i - 2] == cb):
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > limit:
            return limit + 1
        prev2, prev = prev, cur
    return prev[-1]


class Matcher:
    def __init__(self, lexicon: dict, fuzzy: bool = False) -> None:
        self.fuzzy = fuzzy
        # Word trie: each node is a dict of word -> child node.
        # The entry "$" holds the (key, lang, form) list of a full form.
        self.trie: dict = {}
        self.labels = {}
        self.folded: dict[str, str] = {}
        for key, entry in lexicon["keys"].items():
            self.labels[key] = entry.get("label_en") or key
            blocks = [(False, entry["forms"]), (True, entry.get("negated_forms", {}))]
            for negated, lang, forms in [(n, lang, forms) for n, block in blocks
                                         for lang, forms in block.items()]:
                for form in forms:
                    parts = [w.norm for w in words(form)]
                    if not parts:
                        continue
                    node = self.trie
                    for part in parts:
                        node = node.setdefault(part, {})
                        self.folded.setdefault(part, fold(part))
                    owners = node.setdefault("$", [])
                    if (key, lang, form, negated) not in owners:
                        owners.append((key, lang, form, negated))

    @classmethod
    def from_file(cls, path: Path = LEXICON, fuzzy: bool = False) -> "Matcher":
        with open(path, encoding="utf-8") as fh:
            return cls(json.load(fh), fuzzy=fuzzy)

    def _step(self, node: dict, word: str) -> list[tuple[dict, int, bool]]:
        """Children of node that match word: (child, edits, exact)."""
        out = []
        for v in variants(word):
            if v in node:
                return [(node[v], 0, True)]
        if not self.fuzzy:
            return out
        for v in variants(word):
            fv = fold(v)
            limit = max_edits(fv)
            for part, child in node.items():
                if part == "$":
                    continue
                fp = self.folded[part]
                if fp[:1] != fv[:1]:  # the first letter must be the same
                    continue
                d = distance(fv, fp, min(limit, max_edits(fp)))
                if d <= min(limit, max_edits(fp)):
                    out.append((child, d, False))
        return out

    def _longest(self, ws: list[Word], i: int) -> tuple[int, int, bool, list]:
        """Return (end, edits, exact, owners) of the best form that starts at i.

        The longest form wins. For the same length, fewer edits win.
        """
        best = (i, 0, True, [])
        frontier = [(self.trie, 0, True)]
        j = i
        while frontier and j < len(ws):
            seen: dict[int, tuple[dict, int, bool]] = {}
            for node, edits, exact in frontier:
                for child, d, ex in self._step(node, ws[j].norm):
                    cand = (child, edits + d, exact and ex)
                    old = seen.get(id(child))
                    if old is None or (cand[1], not cand[2]) < (old[1], not old[2]):
                        seen[id(child)] = cand
            frontier = list(seen.values())
            j += 1
            ends = [f for f in frontier if "$" in f[0]]
            if ends:
                low = min((e, not x) for _, e, x in ends)
                owners = [o for n, e, x in ends if (e, not x) == low for o in n["$"]]
                best = (j, low[0], not low[1], owners)
        return best

    def match(self, text: str) -> list[Match]:
        ws = words(text)
        # All candidates: the best form at each word position.
        candidates = []
        for i in range(len(ws)):
            end, edits, exact, owners = self._longest(ws, i)
            if owners:
                candidates.append((i, end, edits, exact, owners))
        # Longest spans first, then exact before fuzzy, then fewer edits.
        # A span that overlaps a kept span is dropped. Thus
        # "j'ai mal a la gorge" keeps "mal a la gorge", not "j'ai mal".
        candidates.sort(key=lambda c: (c[0] - c[1], not c[3], c[2], c[0]))
        used = [False] * len(ws)
        kept = []
        for cand in candidates:
            i, end = cand[0], cand[1]
            if not any(used[i:end]):
                used[i:end] = [True] * (end - i)
                kept.append(cand)
        kept.sort(key=lambda c: c[0])

        out: list[Match] = []
        for i, end, edits, exact, owners in kept:
            start_c, end_c = ws[i].start, ws[end - 1].end
            seen = set()
            for key, lang, form, negated in owners:
                if key in seen:  # one flag per key for one span
                    continue
                seen.add(key)
                out.append(Match(key, self.labels[key], lang, form,
                                 text[start_c:end_c], start_c, end_c,
                                 fuzzy=not exact, edits=edits, negated=negated))
        return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--text", help="text to check (default: read lines from stdin)")
    parser.add_argument("--lexicon", type=Path, default=LEXICON)
    parser.add_argument("--json", action="store_true", help="print one JSON line per input")
    parser.add_argument("--fuzzy", action="store_true",
                        help="also accept spelling errors and Arabizi spelling variants")
    args = parser.parse_args()

    matcher = Matcher.from_file(args.lexicon, fuzzy=args.fuzzy)
    lines = [args.text] if args.text is not None else sys.stdin.read().splitlines()
    for line in lines:
        found = matcher.match(line)
        if args.json:
            print(json.dumps({"text": line, "matches": [asdict(m) for m in found]},
                             ensure_ascii=False))
            continue
        print(line)
        if not found:
            print("  (no symptom found)")
        for m in found:
            how = ("NO, " if m.negated else "") + (f"fuzzy ~{m.form!r}" if m.fuzzy else "exact")
            print(f"  {m.key:28} {m.text!r:30} {m.lang:7} {how:28} {m.label_en}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
