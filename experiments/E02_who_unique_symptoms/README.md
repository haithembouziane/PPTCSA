# E02: list of the unique WHO triage symptoms

Status: final.

## 1. Purpose

This experiment makes the list of all symptom names that the WHO triage
criteria use. Each name occurs one time in the list.

## 2. Inputs

| File | Use |
|---|---|
| `results/WHO/WHO_data.json` | The WHO Interagency Integrated Triage criteria (adult and child). Each criterion has a `symptoms` list. |

## 3. Method

1. The script reads `WHO_data.json`.
2. It finds each `symptoms` list in the file, at all levels.
3. It keeps each name one time only. It ignores empty names.
4. It stops with an error if a name is not a text string.
5. It sorts the names alphabetically. Upper case and lower case have the same order.
6. It writes one name on each line.

The script does not use the network or a random value. Thus the same input
always gives the same output bytes.

## 4. Outputs

| File | Content |
|---|---|
| `results/WHO/WHO_unique_symptoms.txt` | 101 WHO symptom names, one name on each line. |

76 of these names are WHO keys in `results/symptoms/symptoms.json`. The other
25 names have a DDXPlus symptom with the same meaning (see
`results/mapping_WHO_DDXPlus.json`).

## 5. Procedure

Do these steps from the project root.

1. Run the experiment:
   ```bash
   python3 experiments/E02_who_unique_symptoms/extract_who_unique_symptoms.py
   ```
2. To write to a different file, add `--output FILE`. To read a different file, add `--input FILE`.
3. Run the tests:
   ```bash
   python3 -m unittest scripts/test_processing.py
   ```
   The test `test_regenerated_list_matches_checked_in_artifact` makes sure that
   the output is equal to the file in `results/WHO/`.
