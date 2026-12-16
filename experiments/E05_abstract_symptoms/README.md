# E05: abstract form of each symptom

Status: DRAFT. A clinician must review the types and concepts.

## 1. Purpose

This experiment gives each of the 187 symptom keys an abstract form:
`concept {attribute: value}`. Keys with the same general idea get the same
concept. The form can be changed back to the DDXPlus code.

| Code | Abstract form |
|---|---|
| `E_14` | `pain {location: chest, context: at_rest}` |
| `E_55_@_V_159` | `pain {location: breast(R)}` |
| `E_56_@_7` | `pain {intensity: 7}` |
| `E_103` | `smell {change: loss}` |
| `animal bite` (WHO) | `bite {agent: animal}` |
| `snake bite` (WHO) | `bite {agent: animal, species: snake}` |

## 2. Inputs

| File | Use |
|---|---|
| `results/symptoms/symptoms.json` | The 187 keys, their type, evidence code and values. |
| `abstract_source.yaml` | The abstract form of each key. A person writes this file. |

## 3. Method

1. Each key has a `type`, a `concept` and `attributes` in the YAML file.
   - `type`: `symptom`, `attribute` (a detail of a symptom), `sign` (a person sees it), `measurement`, `event` or `context`.
   - A list of concepts means "one or more of these". `any` means that the question does not name the symptom.
   - The value `"?"` is a slot. The value of the patient fills it.
2. The script finds these errors. An error stops the script with exit code 1, and the script does not write `abstract_symptoms.json`:
   - A key is missing, unknown, or in the YAML file two times.
   - A type, concept or attribute is not correct.
   - A C or M key does not have one slot, or a B or WHO key has a slot.
   - Two keys or two codes have the same abstract form.
   - A `parent` is unknown, makes a cycle, or repeats a relation that the forms already show.
3. It finds the general keys (`parents`) of each key. If the key is true, its parents are also true.
   - A form that has all the details of another form, and more, is the more specific one. For example, `snake bite` is below `animal bite`.
   - The optional YAML field `parent` gives the relations that the forms do not show. For example, `high temperature` is below `fievre`.
4. It changes each code to its abstract form and back. The report gives the result.

The script does not use the network or a random value. Thus the same inputs
always give the same output bytes.

## 4. Outputs

| File | Content |
|---|---|
| `results/abstract/abstract_symptoms.json` | For each key: `type`, `concepts`, `attributes`, `form`, `evidence_code`, `parents`. C and M keys also have `slot` and `values` (code → English name). Some keys have a `note`. |
| `results/abstract/abstract_symptoms_report.md` | Counts, keys of each concept, general and specific keys, keys to review, errors. |

## 5. Procedure

Do these steps from the project root.

1. Run the experiment:
   ```bash
   python3 experiments/E05_abstract_symptoms/build_abstract.py
   ```
   To validate only, add `--check`.
2. To see the abstract form of some codes:
   ```bash
   python3 experiments/E05_abstract_symptoms/build_abstract.py --show E_14 E_55_@_V_159 "snake bite"
   ```
3. Run the tests:
   ```bash
   python3 -m unittest scripts/test_processing.py
   ```

In Python, `Codec(entries).encode(code)` and `.decode(form)` do the two conversions.

## 6. Limits

1. The conversion test shows that no information is lost. It does not show that the concepts are medically correct.
2. One code gives one form. DDXPlus does not link the details: if a patient has two pain locations and one intensity, the location of that intensity is not known. Do not join the forms.
3. The values `nowhere` (`V_123`) and `NA` (`V_11`) mean "no information" or "not present". Thus `pain {location: nowhere}` is not a pain, and it does not make its general key `douleurxx` true.
4. `obstipation` (`E_150`) means that the patient CAN pass stools or gas, because this is the DDXPlus question. The key name means the opposite. A blocked patient is a "no": `stool_or_gas_passage {polarity: unable}`. This form has no code, so do not give `E_150` to this patient. The lexicon (E04) marks these phrases as `negated`.
5. If a key and its parent have different WHO levels, use the most urgent level. For example, a snake bite is red and an animal bite is yellow: a snake bite stays red.
6. The parents come from the meaning of the questions. The DDXPlus patients do not always obey them: a patient can have `toux_sev` without `toux`.
7. `heart rate abnormality` (below 50 or above 150) is not the parent of `high heart rate` and `low heart rate`, because WHO uses different limits for them (60 and 130 for adults).
8. A patient can give details that DDXPlus does not have, for example a duration. These details have no code.
