# Naive Bayes symptom model: short guide

**The current model is in Section 11.** Sections 3 to 10 describe the first model. For an overview, see the [main README](../README.md).

This folder has everything for the symptom model. It holds the data, the code, and the trained model.
The model takes the symptoms of a user and predicts the pathology. Each prediction shows the severity of the pathology.
The model then picks the next question with information gain.

## 1. Folders

```text
naive_bayes_model/
  README.md       This guide.
  data/           The input data.
  code/           train.py (training) and nb.py (the model).
  model/          The trained model and its results.
```

## 2. Data files (`data/`)

| File | Use |
|---|---|
| `release_train_patients` | Training patients (1,025,602). |
| `release_validate_patients` | Validation patients (132,448). |
| `release_test_patients` | Test patients (134,529). |
| `release_evidences.json` | Gives the type, the default value, and the question for each evidence. |
| `release_conditions.json` | Gives the severity of each pathology. |
| `evidence_code_to_symptom_name.json` | Maps each E_xx code to its standardized name. |

The patient files are standardized. The E_xx codes are replaced by names.
Example: `E_55_@_V_29` is now `douleurxx_endroitducorps_@_V_29`.
The script `../code/standardize_patient_evidences.py` made these files from `../input/`.

## 3. Model files (`model/`)

| File | Content |
|---|---|
| `naive_bayes_model.json` | The pathologies, their severity, the priors, P(feature \| pathology), and the feature list. |
| `symptom_vocabulary.csv` | All 957 feature names with their questions. Map the extracted keywords to these names. |
| `metrics.json` | The accuracy results (Section 7). |

## 4. Steps

Run the commands from this folder.

Step 1. Train the model. This takes about 1 minute.

```bash
python3 code/train.py
```

Step 2. Try the model.

```bash
python3 code/nb.py --yes dyspn fievre toux --no douleurxx
python3 code/nb.py --interactive --yes dyspn
```

The scripts use only standard Python. They need no packages.

## 5. How the model works

**Features.** There are 957 binary features.
- A yes/no symptom is one feature (208 features). Example: `dyspn` (shortness of breath).
- A symptom with values has one feature for each value (749 features).
  - Example: `douleurxx_endroitducorps_@_V_29` (pain in the lower chest).
  - Example: `douleurxx_intens_@_7` (pain intensity 7).
- A default value means "not present", so it is not a feature. Examples: pain location "nowhere" and travel "N".

**Input.** The input is a dict of features. Each value is 1, 0, or None.

| Value | Meaning |
|---|---|
| `1` | The user has the symptom. |
| `0` | The user said no. |
| `None` | The user does not know. |

A feature that is not in the dict is unknown.

**Model.** The model is a Bernoulli Naive Bayes with Laplace smoothing (alpha = 1).

**Prediction.** `predict()` returns the most probable pathologies. Each one has its probability and its severity (1 = most severe).

**Next question.** `next_questions()` takes the `top_k` most probable pathologies (default 5) and scales their probabilities to sum to 1.
For each question that is not answered yet, it computes:

```text
IG = H(top_k) - [ P(yes) * H(top_k | yes) + P(no) * H(top_k | no) ]
```

The question with the highest IG is asked next. These questions are not candidates:
- A question that is already in the dict.
- A follow-up question whose parent question is not 1. Example: pain location before "do you have pain".
- A different value of a categorical question that already has an answer.

## 6. Use as a library

```python
from nb import NaiveBayesTriage
m = NaiveBayesTriage.load("model/naive_bayes_model.json")
answers = {"dyspn": 1, "fievre": 1, "toux": 1}
m.predict(answers, top=5)                  # [{'pathology', 'probability', 'severity'}, ...]
m.next_questions(answers, top_k=5, n=3)    # [{'feature', 'ask', 'information_gain', 'p_yes'}, ...]
```

## 7. Results (`model/metrics.json`)

| Test | Top-1 | Top-3 |
|---|---:|---:|
| Test set, all evidence known | 99.7% | 100% |
| Test set, only the initial evidence | 12.7% | 17.9% |

These results show how the model does with a question loop. The test used 500 test patients. Each patient starts from the initial evidence. The model asks the question with the best IG, and the patient's record gives the answer.

| Questions asked | 0 | 5 | 10 | 20 |
|---|---:|---:|---:|---:|
| Top-1 accuracy, `unknown="zero"` | 12.6% | 18.4% | 23.2% | 34.6% |
| Top-1 accuracy, `unknown="skip"` | 37.2% | 84.6% | 95.4% | 99.4% |

## 8. Unknown values: "zero" or "skip"

The model has two modes for unknown features.

- **`unknown="zero"`** (default). An unknown feature counts as 0. This is the original design.
  - After 3 symptoms, the other 954 features all count as "no".
  - The model then gives one pathology almost 100%. Example: `dyspn`, `fievre`, `toux` give Tuberculosis 100%.
  - All information gains are close to 0, so the next question has no real effect.
- **`unknown="skip"`**. An unknown feature is not used. Only 1 and 0 answers change the result.
  - The next questions do useful work: top-1 accuracy goes from 37% to 95% in 10 questions.

We recommend `unknown="skip"` for the question loop. To use it, pass `unknown="skip"` or `--unknown skip`. The "zero" mode is correct only when all symptoms are known, as in the full test set.

## 9. Notes

- The data is synthetic. A rule system made it, so the 99.7% result with all evidence known is high. Do not expect this result on real users.
- 457 features never appear in training, for example rare pain locations. They have a small smoothed probability and almost no IG.
- A pathology with severity 1 or 2 can be dangerous even when its probability is low. The output shows the severity so that the app can warn about it.

## 10. Videos (`videos/`)

The videos are not in the Git repository. They describe the first models, not the triage model of Section 11.

| File | Content | Length |
|---|---|---:|
| `1_the_model.mp4` | Features, input values, Naive Bayes, information gain. | 1:50 |
| `2_the_steps.mp4` | Step 0 to Step 3 and the question loop in an app. | 1:29 |
| `3_the_output.mp4` | Test results, an example output, the question-loop chart, "zero" vs "skip". | 1:47 |

`code/make_videos.py` makes the videos from `model/metrics.json`. It needs Pillow and imageio-ffmpeg, and it uses the macOS `say` command for the voice:

```bash
python3 -m venv /tmp/videnv && /tmp/videnv/bin/pip install pillow imageio-ffmpeg
/tmp/videnv/bin/python code/make_videos.py model videos /tmp/frames
```

## 11. Triage model: one map in, one result out (use this one)

`code/triage.py` is the current model. It uses symptoms, antecedents, age and sex. Sections 4 to 8 describe the first model (`nb.py`), which stays here for comparison.

**Input.** One map with 225 features. `model/input_template.json` has all the keys, set to null. A missing key counts as null.

| Type | Features | Value |
|---|---:|---|
| binary | 210 | `1` = yes, `0` = no, `null` = unknown |
| scale_0_10 | 6 | `0` to `10`, `null` = unknown |
| choice | 2 | a value name, `0` = none, `null` = unknown |
| multi_choice | 5 | a list of value names, `[]` = none, `null` = unknown |
| `AGE`, `SEX` | 2 | years; `"M"` or `"F"`; `null` = unknown |

A null feature is not used. It does not count as 0.
`data/feature_map.json` gives the type, the values, the question and the tree name of each key. Keys can be the standardized names or the tree names.

**Output.** `pathology`, `severity`, `probability`, `next_symptom`, and four `alternatives`.
`severity` has 3 levels: 1 = severe (DDXPlus 1 or 2), 2 = moderate (3 or 4), 3 = mild (5). Sections 3 to 10 use the DDXPlus scale from 1 to 5.
`next_symptom` is only the key; `data/feature_map.json` gives its question and values, and `predict_detailed()` returns them too. It is null when no question is left. See `model/example_input.json` and `model/example_output.json`.

```python
from triage import TriageModel
m = TriageModel.load()
m.predict({"AGE": 34, "SEX": "F", "fievre": 1, "douleurxx_endroitducorps": ["lower chest"]})
m.predict(answers, asked=["toux"])    # the user does not know: do not ask about toux again
```

```bash
python3 ../code/build_feature_map.py                 # tree + feature_map.json
python3 code/train_triage.py                         # train and test
python3 code/triage.py model/example_input.json
python3 code/triage.py --interactive
```

**Results** on 3,000 test patients (right pathology / right severity). Details are in `model/triage_metrics.json`.

| Questions asked | 0 | 3 | 5 | 10 |
|---|---:|---:|---:|---:|
| Start: 1 symptom | 33.6% / 56.4% | 80.3% / 90.2% | 90.2% / 95.5% | 98.3% / 99.0% |
| Start: 5 symptoms | 93.0% / 96.9% | 99.4% / 99.5% | 99.4% / 99.6% | 99.6% / 99.6% |

One question now asks for the whole answer (for example, all pain locations). The first model asked about one value at a time.

**Correction: `obstipation` (E_150).** The released question asks if the patient is able to pass stools or gas, but in the data a yes means unable. We now ask "Are you unable to pass stools or gas since your symptoms increased?". The file `release_evidences.json` is not changed.
