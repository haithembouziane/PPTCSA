# Data pipeline: short guide

For the triage model, see the [main README](../README.md). All paths below are relative to the project root.

This work builds a file with symptom frequencies for each pathology.
It then removes the WHO triage symptoms that have a match in that file.

Use this guide with the `input` folder.
Use the scripts in `code`.

## 1. Folders

```text
symptoms/            Project root.
  docs/              This guide.
  code/              The data scripts.
  input/             All input files.
  output/            All result files.
```

## 2. Input files

| File | Use |
|---|---|
| `input/release_conditions.json` | Gives pathology names, symptom names, and severity. |
| `input/release_evidences.json` | Gives the type, the default value, and the English name of each value. |
| `input/release_train_patients` | Gives the training patients. |
| `input/release_validate_patients` | Gives the validation patients. |
| `input/release_test_patients` | Gives the test patients. |
| `input/evidence_code_to_symptom_name.json` | Maps each evidence code to a French symptom name. |
| `input/mapping_WHO_DDXPlus.json` | Gives the match status of each WHO symptom. |

## 3. Output files

| File | Content |
|---|---|
| `output/DDXPlus/DDXPlus_Final_Symptoms.json` | One record for each pathology. The record has severity, patient count, and symptom frequencies. |
| `output/WHO/WHO_data.json` | WHO triage rules after the removal of matched symptoms. |
| `output/WHO/WHO_unique_symptoms.txt` | WHO symptom names after the removal of matched names. |
| `abstract_tree.html` | The symptom tree with the antecedents. `code/build_feature_map.py` makes it from `input/abstract_tree_original.html`. |
| `naive_bayes_model/data/feature_map.json` | Maps each key to the tree, with its type, values and question. |
| `naive_bayes_model/data/release_*_patients` | The patient files with symptom names in place of E_xx codes. The Naive Bayes model uses them. See `naive_bayes_model/README.md`. |

Step 2 removed 26 symptom entries and 15 questions from the WHO files.

## 4. Steps

Run the commands from the project root.

Step 0. Standardize the patient files for training. This step replaces each E_xx code in `EVIDENCES` and `INITIAL_EVIDENCE` with its name from `input/evidence_code_to_symptom_name.json`. It keeps the value after `_@_`. Example: `E_55_@_V_29` becomes `douleurxx_endroitducorps_@_V_29`. All other columns stay the same.

```bash
python3 code/standardize_patient_evidences.py
```

Step 1. Build the DDXPlus result.

```bash
python3 code/build_pathology_symptom_frequencies.py --include-defaults
```

Step 2. Update the WHO files.

```bash
python3 code/remove_matched_triage_symptoms.py
```

## 5. Rules

Read these rules before you change a script.

1. Step 1 reads the three patient files. It groups the patients by pathology.
2. Step 1 uses the French symptom names from the condition file.
3. The frequency of a symptom is the percentage of patients with that pathology who have the symptom.
4. The frequency of a value is the percentage of patients with that symptom who have the value.
5. A value label has the English name and the raw code. Example: `breast(R) (V_159)`.
6. `--include-defaults` counts the default value of a type C or type M evidence. The current result uses this flag. If you do not use it, some symptoms have count 0.
7. A count of 0 means that no patient has the symptom with a non-default value. A binary evidence is absent when its code is not in the patient file.
8. Step 2 finds the WHO symptoms with status `match`. It removes each one from every `symptoms` list.
9. Step 2 removes a question when its `symptoms` list is empty.

## 6. Checks

After Step 1 and Step 2, check these values.

| Check | Expected value |
|---|---:|
| Pathologies in the DDXPlus file | 49 |
| Patients in the DDXPlus file | 1,292,579 |
| WHO symptoms with status `match` | 12 |
| Questions in `WHO_data.json` | 139 |
| Names in `WHO_unique_symptoms.txt` | 101 |
| Matched names left in the WHO files | 0 |

## 7. Notes

- The scripts use the paths in Section 2. You can change a path with a command option. Run a script with `--help` to see the options.
- The WHO mapping file is supplied in the input folder. The scripts do not build it.
- The original WHO triage file (`triage_rules.json`) is not in the input folder. By default, Step 2 reads `output/WHO/WHO_data.json` and rewrites it in place. A repeat run removes nothing. To start from the original file, pass `--who-input path/to/triage_rules.json`.
- The scripts find `input/` and `output/` from their own location, so you can run them from any folder.
- The source data is synthetic. Use it for research only.
