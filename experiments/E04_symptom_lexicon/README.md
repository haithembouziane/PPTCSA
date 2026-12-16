# E04: multilingual symptom lexicon

Status: DRAFT. A native speaker must review the `dz_ar` and `dz_lat` forms.

## 1. Purpose

This experiment makes a lexicon: the words and short phrases that a patient
can write for each symptom, each value and each body part. The lexicon has
5 languages: `en`, `fr`, `ar`, `dz_ar` (Darija, Arabic script) and `dz_lat`
(Darija, Latin script). The symptom matchers (`scripts/direct_match.py`,
`scripts/llm_match.py`) use the lexicon to find symptoms in a text.

## 2. Inputs

| File | Use |
|---|---|
| `results/symptoms/symptoms.json` | The schema: the 187 keys, their type and their allowed values. |
| `source/keys_ddxplus.yaml` | Forms for the 111 DDXPlus keys. |
| `source/keys_who.yaml` | Forms for the 76 WHO keys. |
| `source/values.yaml` | Forms for the scales, the yes/no values, the pain types, the colours and the sides. |
| `source/body_parts.yaml` | Forms for the body locations. |

The 4 YAML files are the only inputs that a person writes. Use
`scripts/review_lexicon.py` to review and change them in a browser.

## 3. Method

1. The script reads the schema and the 4 YAML files.
2. For each entry, it removes duplicate forms. It keeps the language order `en`, `fr`, `ar`, `dz_ar`, `dz_lat`.
   A key can also have a `negated` block: phrases that mean the answer "no" to the question of the key.
   For example, `obstipation` asks "Have you been able to pass stools or gas?", thus "can't pass gas" is a `negated` phrase.
3. It finds these errors. An error stops the script with exit code 1, and the script does not write `lexicon.json`:
   - A schema key has no entry, or an entry has no schema key.
   - A key is in two YAML files.
   - A numeric C key has no scale family, or it is in two families.
   - A value code of the schema has no forms (except the default codes `V_11` and `V_123`).
4. It finds warnings, for example an empty language block.
5. It finds collisions: one normalized form that points to two different entries.
   The direct matcher cannot separate these entries. Review each collision.
6. It writes `lexicon.json` and the report.

The function `normalize` in `build_lexicon.py` is the only normalization.
The build and `scripts/direct_match.py` both use it. It changes text to lower case,
removes accents and Arabic diacritics, and changes the Arabic letters أ إ آ ٱ to ا,
ى to ي, ة to ه, ؤ to و, and ئ to ي.

The script does not use the network or a random value. Thus the same inputs
always give the same output bytes.

## 4. Outputs

| File | Content |
|---|---|
| `results/lexicon/lexicon.json` | The lexicon: keys, values, scales, sides and body parts, with forms in 5 languages. |
| `results/lexicon/lexicon_report.md` | Errors, warnings and form collisions. |

## 5. Procedure

Do these steps from the project root.

1. Install the dependency if it is not installed:
   ```bash
   pip install pyyaml
   ```
2. Run the experiment:
   ```bash
   python3 experiments/E04_symptom_lexicon/build_lexicon.py
   ```
   Make sure that the output starts with `OK`.
3. To use different YAML files, add `--source-dir DIR`. To write to a different folder, add `--out-dir DIR`.
4. Read `results/lexicon/lexicon_report.md` and examine each collision.
5. To review the forms in a browser:
   ```bash
   python3 scripts/review_lexicon.py
   # open http://127.0.0.1:8765
   ```
   A save changes the YAML files and runs this build again.
