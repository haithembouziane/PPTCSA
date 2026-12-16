# Data guide

The data is not in this GitHub repository. It is in the Hugging Face dataset
[`haibou1/clinical_triage`](https://huggingface.co/datasets/haibou1/clinical_triage).
The dataset has the same folders as this repository: `data/` and `results/`.

To get the data:

```bash
pip install -r requirements.txt
python3 scripts/download_from_hf.py                 # all (about 850 MB)
python3 scripts/download_from_hf.py --only results  # results/ only (about 1 MB)
```

To publish a change (you must be logged in with `hf auth login`):

```bash
python3 scripts/upload_dataset_to_hf.py --path results/questions          # preview
python3 scripts/upload_dataset_to_hf.py --path results/questions --upload # upload
```

## 1. Kinds of files

| Kind | Meaning | Change it by hand? |
|---|---|---|
| **External** | Copy of a public source. | No. |
| **Curated** | Written and reviewed by a person. | Yes. Then run the experiments that use it. |
| **Generated** | Made by an experiment in `experiments/`. | No. Change the inputs and run the experiment again. |

## 2. `data/`: DDXPlus (external)

DDXPlus is a synthetic dataset of 1.3 million patients, 49 pathologies and
223 evidences (symptoms and antecedents). Licence: CC-BY.
Paper: <https://arxiv.org/abs/2205.09148>. `data/README.md` is the original description.

| File | Size | Content |
|---|---|---|
| `data/release_evidences.json` | 199 KB | 223 evidences. Each evidence has an id (`E_91`), a `name`, `question_en`, `question_fr`, `data_type` (`B` binary, `C` categorical, `M` multi-choice), `default_value`, `possible-values` and `value_meaning` (value code `V_123` → `en`/`fr` names). |
| `data/release_conditions.json` | 27 KB | 49 pathologies. Each one has `cond-name-eng`, `icd10-id`, `severity`, and its `symptoms` and `antecedents` (evidence names). |
| `data/release_train_patients/release_train_patients` | 671 MB | CSV, 1,025,602 patients. |
| `data/release_validate_patients/release_validate_patients` | 87 MB | CSV, 132,448 patients. |
| `data/release_test_patients/release_test_patients` | 89 MB | CSV, 134,529 patients. |

Patient CSV columns: `AGE`, `SEX`, `PATHOLOGY` (English name),
`EVIDENCES` (Python list text, for example `['E_91', 'E_55_@_V_89']`;
`_@_` separates an evidence and its value), `INITIAL_EVIDENCE`,
`DIFFERENTIAL_DIAGNOSIS` (list of `[pathology, probability]`).

## 3. `results/`

### 3.1 Symptom schema (curated)

| File | Content |
|---|---|
| `results/symptoms/symptoms.json` | **The central file.** 187 symptom keys: 111 DDXPlus keys (`evidence_code`, `type`, `values`, `question_en`, `question_fr`) and 76 WHO triage keys that have no DDXPlus equivalent (`source: "WHO"`, `note` tells why). All experiments use the keys of this file. |
| `results/WHO/WHO_data.json` | WHO Interagency Integrated Triage Tool, adult (12 years and older) and child (under 12). For each age group: red and yellow criteria and high-risk vital signs. Each criterion has a `question`, its `symptoms` and its `source_ids`. |
| `results/mapping_WHO_DDXPlus.json` | For each WHO symptom: the DDXPlus keys (and values) with the same meaning, a status (`match`, `partial`, `unknown`) and the frequencies per pathology. `metadata` explains how to read the values. |

### 3.2 Experiment outputs (generated)

| File | Experiment | Content |
|---|---|---|
| `results/questions/symptom_questions.json` | E01 | One question for each of the 187 keys in `en`, `fr`, `ar`, `dz_ar`, `dz_lat`, with `origin`, `asked_to`, `status` and the WHO criteria. |
| `results/questions/symptom_questions_report.md` | E01 | Counts, errors, warnings, SHA-256 of the inputs. |
| `results/WHO/WHO_unique_symptoms.txt` | E02 | 101 WHO symptom names, one on each line, sorted. |
| `results/DDXPlus/DDXPlus_Final_Symptoms.json` | E03 | For each of the 49 pathologies: patient count, and for each symptom: `frequency` (% of patients), `count`, and for C/M symptoms the `values` (%) and `value_counts`. |
| `results/lexicon/lexicon.json` | E04 | Words and phrases for each key, value, scale, side and body part in 5 languages. The matchers in `scripts/` read this file. |
| `results/lexicon/lexicon_report.md` | E04 | Errors, warnings and form collisions. |
| `results/abstract/abstract_symptoms.json` | E05 | For each of the 187 keys: its `type`, and its abstract form `concept {attribute: value}`, for example `pain {location: chest, context: at_rest}`. `parents` gives the more general keys: `snake bite` → `animal bite`. |
| `results/abstract/abstract_symptoms_report.md` | E05 | Counts, keys of each concept, keys to review, errors. |

### 3.3 Old files on Hugging Face

These files are still on Hugging Face, but no script uses them:

| File | Reason |
|---|---|
| `results/lexicon/source/*.yaml` | Old copy. The lexicon sources are now in git: `experiments/E04_symptom_lexicon/source/`. |
| `results/symptoms/symptom_dictionary.json` | Old input of E03. E03 now uses `results/symptoms/symptoms.json`. |

### 3.4 Languages

| Code | Language |
|---|---|
| `en` | English |
| `fr` | French |
| `ar` | Modern Standard Arabic |
| `dz_ar` | Algerian Darija, Arabic script |
| `dz_lat` | Algerian Darija, Latin script (Arabizi: 2=ء 3=ع 7=ح 9=ق kh=خ gh=غ ch=ش dh=ض/ظ) |

## 4. Data flow

```
data/release_evidences.json ─┐
data/release_conditions.json ┼─► results/symptoms/symptoms.json (curated)
results/WHO/WHO_data.json ───┘            │
        │                                 ├─► E01 ─► results/questions/
        ├─► E02 ─► results/WHO/WHO_unique_symptoms.txt
        │                                 ├─► E03 (+ patient CSVs) ─► results/DDXPlus/
        │                                 ├─► E04 (+ experiments/E04_symptom_lexicon/source/) ─► results/lexicon/
        │                                 └─► E05 (+ abstract_source.yaml) ─► results/abstract/
        └────────────────────────────────────► E01 (WHO criteria)
```

The inputs, outputs and commands of each experiment are in
[`experiments/experiments.yaml`](../experiments/experiments.yaml).
