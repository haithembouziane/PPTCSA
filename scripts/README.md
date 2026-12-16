# Tools

This folder has the tools of the project: the symptom matchers, the web pages,
the Hugging Face uploader and the tests.

The scripts that make files in `results/` are experiments. They are in
`experiments/` (see `experiments/experiments.yaml`):

| Experiment | Script | Output |
|---|---|---|
| E01 | `experiments/E01_symptom_questions/build_questions.py` | `results/questions/` |
| E02 | `experiments/E02_who_unique_symptoms/extract_who_unique_symptoms.py` | `results/WHO/WHO_unique_symptoms.txt` |
| E03 | `experiments/E03_ddxplus_symptom_summary/build_ddxplus_symptom_summary.py` | `results/DDXPlus/DDXPlus_Final_Symptoms.json` |
| E04 | `experiments/E04_symptom_lexicon/build_lexicon.py` | `results/lexicon/` |
| E05 | `experiments/E05_abstract_symptoms/build_abstract.py` | `results/abstract/` |

The WHO/DDXPlus correspondence table (`results/mapping_WHO_DDXPlus.json`) and
`results/symptoms/symptoms.json` are curated files. No script makes them.

## Download the data from Hugging Face

The data is not in git. Get `data/` and `results/` with:

```bash
python3 scripts/download_from_hf.py                 # all (about 850 MB)
python3 scripts/download_from_hf.py --only results  # results/ only
```

## Publish on Hugging Face

Install and authenticate the Hugging Face CLI if needed:

```bash
curl -LsSf https://hf.co/cli/install.sh | bash
hf auth login
```

Preview the exact files and byte total first:

```bash
python3 scripts/upload_dataset_to_hf.py
```

To upload only one file or folder, add `--path` (it must be inside `data/` or
`results/`; repeat the option for more paths):

```bash
python3 scripts/upload_dataset_to_hf.py --path results/questions --upload
```

The uploader is intentionally restricted to `data/` and `results/`. It does
not upload the repository root or `scripts/`. Publish those two folders to the
`haibou1/clinical_triage` dataset repository only when ready:

```bash
python3 scripts/upload_dataset_to_hf.py --upload
```

The target dataset repository must be accessible to the logged-in Hugging Face
account. The dataset's source README describes the patient records as synthetic
and the dataset as CC-BY; the files are published to the configured repository
according to its existing visibility and Hub settings.

## Find symptoms in a text (direct match)

```bash
python3 scripts/direct_match.py --text "3andi k7a w j'ai mal à la gorge"
echo "rani s5oun" | python3 scripts/direct_match.py --json
```

The matcher reads `results/lexicon/lexicon.json` and searches the forms of all
languages at the same time, so a text can mix languages. It compares words
after `normalize` from `experiments/E04_symptom_lexicon/build_lexicon.py`, matches only full words, accepts
Arabic words with the prefixes و ف ب ل ال, and keeps the longest match when
two matches overlap. It does not detect
negation in general. Only the phrases in a `negated` block of the lexicon give
`negated: true` (for example "can't pass gas"). Do not count these as present.

Add `--fuzzy` to also accept spelling errors and Arabizi variants (`kha` for
`k7a`, `skhana` for `s5ana`, `feverr` for `fever`). Words of 4 letters or
fewer must still match exactly after Arabizi folding; longer words accept 1
edit (2 edits from 8 letters). Each match shows `fuzzy` and the lexicon form.

## Symptom extraction interface

```bash
python3 scripts/symptom_app.py
# open http://127.0.0.1:8766
```

Write a text, choose a method, and the page marks the symptoms in the text
and lists their lexicon keys. Methods:

- **Direct**: exact lexicon forms (`direct_match.py`).
- **Fuzzy**: the same, plus spelling errors and Arabizi variants.
- **Claude**: `llm_match.py` sends the text and the full symptom list to
  `claude-opus-5-5` and gets back only keys from the list. It also matches
  paraphrases and marks negated symptoms (shown struck through). It needs
  `pip install anthropic` and a credential (`ant auth login`, or set
  `ANTHROPIC_API_KEY`). Each request is billed; the symptom list is cached
  between requests.
- **Groq**: the same prompt and output format through the Groq API (model
  `GROQ_MODEL`, default `openai/gpt-oss-120b`). Put `GROQ_API_KEY=...` in the
  project `.env` file or export it. The full list is about 14K tokens; if Groq
  answers "request too large" (free-tier limit), the request is sent again
  with only the keys and English labels. Keep `.env` out of git.

## Lexicon review interface

```bash
python3 scripts/review_lexicon.py
# open http://127.0.0.1:8765
```

Review and change the forms of the lexicon (experiment E04). A save writes the
YAML files in `experiments/E04_symptom_lexicon/source/`, keeps a history in
`results/lexicon/review/`, and runs the E04 build again.

## Tests

```bash
python3 -m unittest scripts/test_processing.py
```
