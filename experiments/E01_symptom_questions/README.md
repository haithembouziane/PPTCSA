# E01: multilingual patient questions for each symptom

Status: DRAFT. Do not use these questions with patients before the review in step 6.

## 1. Purpose

This experiment gives one question for each symptom key in
`results/symptoms/symptoms.json`. There are 187 keys. Each question is in
5 languages:

| Code | Language |
|---|---|
| `en` | English |
| `fr` | French |
| `ar` | Modern Standard Arabic |
| `dz_ar` | Algerian Darija, Arabic script |
| `dz_lat` | Algerian Darija, Latin script (Arabizi) |

The language codes are the same as the codes of the lexicon
(`experiments/E04_symptom_lexicon/source/`).

## 2. Inputs

| File | Use |
|---|---|
| `results/symptoms/symptoms.json` | The 187 keys, their type, their evidence code, and the English and French DDXPlus questions. |
| `data/release_evidences.json` | The DDXPlus evidence file. The script compares each `question_fr` with this file. |
| `results/WHO/WHO_data.json` | The WHO triage criteria. The script copies the criteria of each WHO key to the output. |
| `questions_source.yaml` | The curated questions. This file is the only input that a person writes. |

## 3. Method

### 3.1 DDXPlus keys (111 keys)

1. The English and French questions come from `symptoms.json`. Do not change them.
2. For `boire_ped` and `toux_Aboy`, `symptoms.json` has a corrected English
   question. The original DDXPlus English question is kept in `question_en_dataset`.
3. The `ar`, `dz_ar` and `dz_lat` questions are translations of the English question.
   They keep the meaning of the English question. They do not add or remove clinical content.

### 3.2 WHO keys (76 keys)

1. These keys have no source question.
2. A new English question is written from the WHO criterion in `WHO_data.json`.
3. The French, `ar`, `dz_ar` and `dz_lat` questions are translations of this English question.
4. The field `asked_to` tells who must answer:
   - `patient`: the patient answers.
   - `companion`: a parent or a person with the patient answers (for example, signs of a baby).
   - `clinician`: only a clinician can measure or see the sign (for example, capillary refill time).

### 3.3 Writing rules

1. Use the masculine "you". Use the feminine "you" for pregnancy and menstruation.
2. Keep all numbers and units.
3. For `dz_lat`, use these digits for Arabic sounds: `2`=ء, `3`=ع, `7`=ح, `9`=ق.
   Use `kh`=خ, `gh`=غ, `ch`=ش, `dh`=ض or ظ.
4. Write each value on one line in the YAML file. Put the value in double quotes
   if it contains ": " or ends with ":".

### 3.4 Build and validation

The script `build_questions.py` does these steps:

1. It reads the 4 inputs.
2. For each key, it reads the English and French questions from `symptoms.json`
   (DDXPlus keys) or from the YAML file (WHO keys).
3. It reads `ar`, `dz_ar` and `dz_lat` from the YAML file.
4. It finds these errors. An error stops the script with exit code 1, and the script
   does not write the JSON output:
   - A key is missing from the YAML file, or the YAML file has a key that is not in `symptoms.json`.
   - The `origin` field is incorrect (`ddxplus` for a key with an evidence code, else `generated`).
   - A question is empty.
   - A DDXPlus `question_fr` is different from `release_evidences.json`.
5. It finds these warnings. A warning does not stop the script:
   - A question does not end with `?`, `؟` or `:`.
   - An `ar` or `dz_ar` question has no Arabic letters.
   - An `en`, `fr` or `dz_lat` question has Arabic letters.
   - Two keys have the same question in one language.
   - A WHO key has no criterion in `WHO_data.json`.
6. It writes the JSON output and the report.

The script does not use the network or a language model. The output has no
date and no random value. Thus the same inputs always give the same output bytes.

## 4. Outputs

`results/questions/symptom_questions.json`:

```json
{
  "experiment": "E01_symptom_questions",
  "languages": ["en", "fr", "ar", "dz_ar", "dz_lat"],
  "count": 187,
  "symptoms": {
    "snake bite": {
      "evidence_code": null,
      "type": null,
      "source": "WHO",
      "origin": "generated",
      "asked_to": "patient",
      "status": {"en": "draft", "fr": "draft", "ar": "draft", "dz_ar": "draft", "dz_lat": "draft"},
      "question": {"en": "Did a snake bite you?", "fr": "...", "ar": "...", "dz_ar": "...", "dz_lat": "..."},
      "who_criteria": [{"age_group": "adult_12_plus", "level": "red", "question": "Has a snake bite occurred?"}]
    }
  }
}
```

The `status` of a question is `source` (from DDXPlus) or `draft` (written for this experiment).

`results/questions/symptom_questions_report.md` gives the counts, the errors,
the warnings and the SHA-256 of each input.

## 5. Procedure

Do these steps from the project root.

1. Install the dependency if it is not installed:
   ```bash
   pip install pyyaml
   ```
2. Run the build:
   ```bash
   python3 experiments/E01_symptom_questions/build_questions.py
   ```
   Make sure that the output shows `0 errors`.
3. To validate the YAML file without writing the output, add `--check`.
4. To write the output to a different folder, add `--output DIR`.
5. Run the tests:
   ```bash
   python3 -m unittest scripts/test_processing.py
   ```
6. Publish the output to Hugging Face. First, examine the list of files:
   ```bash
   python3 scripts/upload_dataset_to_hf.py --path results/questions
   ```
   Then upload:
   ```bash
   python3 scripts/upload_dataset_to_hf.py --path results/questions --upload
   ```

## 6. Review before use

1. A native speaker of Algerian Darija must review all `dz_ar` and `dz_lat` questions.
2. An Arabic speaker with medical vocabulary must review all `ar` questions.
3. A clinician must review the 76 `generated` WHO questions.
4. After a review, correct `questions_source.yaml`, run the build again,
   and change the status in `experiments/experiments.yaml`.

## 7. Known limits

1. The DDXPlus French question of `boire_ped` asks the patient ("Avez-vous..."),
   but the corrected English question asks about the child. The French question
   is not changed because it must be equal to `release_evidences.json`.
2. A language model (Claude) wrote the `ar`, `dz_ar` and `dz_lat` questions
   and the 76 WHO questions. Thus the status of these questions is `draft`.
