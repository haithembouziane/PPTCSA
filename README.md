# PPTCSA: Preliminary Patient Triage Chatbot or Smart Appointments

This repository has the code and the experiments of the symptom part of the
project: a multilingual symptom schema (DDXPlus + WHO triage), patient
questions and a lexicon in English, French, Arabic and Algerian Darija, and
tools that find symptoms in a patient's text.

**The data is on Hugging Face**, not in this repository:
[`haibou1/clinical_triage`](https://huggingface.co/datasets/haibou1/clinical_triage).
Read [`docs/DATA.md`](docs/DATA.md) for a description of each data file.

## Quick start

```bash
git clone -b haithem https://github.com/haithembouziane/PPTCSA.git
cd PPTCSA
pip install -r requirements.txt
python3 scripts/download_from_hf.py     # puts data/ and results/ in place (about 850 MB)
python3 -m unittest scripts/test_processing.py
```

## Layout

```
data/          DDXPlus source files          (from Hugging Face, not in git)
results/       curated and generated files    (from Hugging Face, not in git)
experiments/   reproducible experiments: one folder each + experiments.yaml
scripts/       tools: matchers, web pages, Hugging Face upload/download, tests
docs/          documentation (DATA.md)
```

## Experiments

Each experiment has a script, a README (technical procedure) and an entry in
[`experiments/experiments.yaml`](experiments/experiments.yaml) with its inputs,
outputs, command and review needs. All experiments are deterministic: the same
inputs give the same output bytes.

| Id | Title | Output | Status |
|---|---|---|---|
| [E01](experiments/E01_symptom_questions/) | Multilingual patient questions for each symptom | `results/questions/` | draft |
| [E02](experiments/E02_who_unique_symptoms/) | List of the unique WHO triage symptoms | `results/WHO/WHO_unique_symptoms.txt` | final |
| [E03](experiments/E03_ddxplus_symptom_summary/) | Symptom frequencies for each DDXPlus pathology | `results/DDXPlus/DDXPlus_Final_Symptoms.json` | final |
| [E04](experiments/E04_symptom_lexicon/) | Multilingual symptom lexicon | `results/lexicon/` | draft |
| [E05](experiments/E05_abstract_symptoms/) | Abstract form of each symptom: `concept {attribute: value}` | `results/abstract/` | draft |
| [E06](experiments/E06_abstract_lexicon/) | Multilingual lexicon of the abstract forms, and a prototype matcher for pain | `results/abstract_lexicon/` | draft |

Run all:

```bash
python3 experiments/E02_who_unique_symptoms/extract_who_unique_symptoms.py
python3 experiments/E03_ddxplus_symptom_summary/build_ddxplus_symptom_summary.py --include-defaults
python3 experiments/E04_symptom_lexicon/build_lexicon.py
python3 experiments/E01_symptom_questions/build_questions.py
python3 experiments/E05_abstract_symptoms/build_abstract.py
python3 experiments/E06_abstract_lexicon/build_abstract_lexicon.py
```

## Tools

See [`scripts/README.md`](scripts/README.md).

```bash
python3 scripts/direct_match.py --text "3andi k7a w j'ai mal à la gorge"
python3 scripts/symptom_app.py      # http://127.0.0.1:8766  find symptoms in a text
python3 scripts/review_lexicon.py   # http://127.0.0.1:8765  review the lexicon
```

## Workflow for a data change

1. Change a curated file (for example a YAML source in `experiments/`, or `results/symptoms/symptoms.json`).
2. Run the experiments that use it.
3. Run the tests.
4. Upload the changed `results/` folder: `python3 scripts/upload_dataset_to_hf.py --path results/<folder> --upload`.
5. Commit the code and the YAML sources to git.

## Licence

Code: Apache 2.0 (see `LICENSE`). DDXPlus data: CC-BY.
