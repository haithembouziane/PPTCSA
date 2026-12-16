# E03: symptom frequencies for each DDXPlus pathology

Status: final.

## 1. Purpose

This experiment counts, for each of the 49 DDXPlus pathologies, how many
patients have each symptom. For categorical (C) and multi-choice (M) symptoms,
it also counts each value.

## 2. Inputs

| File | Use |
|---|---|
| `data/release_train_patients/release_train_patients` | Patients (CSV), 1,025,602 rows. |
| `data/release_validate_patients/release_validate_patients` | Patients (CSV), 132,448 rows. |
| `data/release_test_patients/release_test_patients` | Patients (CSV), 134,529 rows. |
| `data/release_conditions.json` | The 49 pathologies and the symptoms of each pathology. |
| `data/release_evidences.json` | The evidence codes, their type and the English names of their values. |
| `results/symptoms/symptoms.json` | The evidence code of each DDXPlus symptom key. |

## 3. Method

1. The script reads `symptoms.json`. For each key with an evidence code, it
   makes the link "evidence code → symptom key". It stops with an error if:
   - the evidence code is not in `release_evidences.json`,
   - the `question_fr` of the key is different from the `question_fr` of the evidence,
   - two keys have the same evidence code.
2. For each pathology, it makes an empty entry for each symptom in `release_conditions.json`.
3. It reads each patient row. It finds the pathology from the English name in the
   `PATHOLOGY` column. It reads the `EVIDENCES` column with `ast.literal_eval`.
4. For each symptom of the pathology of the patient, it adds 1 to the count if the
   patient has the symptom. For C and M symptoms, it adds 1 to each value of the patient.
5. With `--include-defaults`, the default value of a C or M symptom is also counted.
   Use this option to get the published file.
6. It calculates the percentages (2 decimals):
   - `frequency` = patients with the symptom / patients with the pathology.
   - each value = patients with the value / patients with the symptom.
7. It sorts the values by count (largest first), then by name. It writes the
   English name of each value with its code, for example `breast(R) (V_159)`.
   For C symptoms, `value` is the most frequent value.

The script does not use the network or a random value. Thus the same inputs
always give the same output bytes. A full run takes approximately 1 minute.

## 4. Outputs

| File | Content |
|---|---|
| `results/DDXPlus/DDXPlus_Final_Symptoms.json` | For each pathology: English name, ICD-10 code, severity, patient count, and for each symptom: type, `frequency`, `count`, and for C and M symptoms `values` (%) and `value_counts`. |

## 5. Procedure

Do these steps from the project root.

1. Run the experiment:
   ```bash
   python3 experiments/E03_ddxplus_symptom_summary/build_ddxplus_symptom_summary.py --include-defaults
   ```
2. For a fast test, add `--limit 100` (100 rows for each patient file) and
   `--output /tmp/summary.json`. Then the script does not change the file in `results/`.
3. Run the tests:
   ```bash
   python3 -m unittest scripts/test_processing.py
   ```

## 6. History

1. Before, the script used `results/symptoms/symptom_dictionary.json` for the link
   between evidence codes and symptom keys. That file is lost. Now the script uses
   `results/symptoms/symptoms.json`. The output with all patients is byte-identical
   to the output that is in git.
