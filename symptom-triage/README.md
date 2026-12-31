# Symptom triage with Naive Bayes

This project takes what is known about a patient (symptoms, medical history, age, sex) and returns:

- the most likely **pathology**,
- its **severity**: 1 = severe, 2 = moderate, 3 = mild,
- the **probability**,
- the **key of the next symptom to ask about**.

It is trained on [DDXPlus](https://github.com/mila-iqia/ddxplus), a dataset of about 1.3 million synthetic patients with 49 pathologies.

> **Research only.** The model learned from synthetic patients and no clinician has validated it. Do not use it for medical decisions.

## Quick start

You need Python 3 and nothing else. The trained model is in the repository, so you do not need to download the dataset.

```bash
cd naive_bayes_model
python3 code/triage.py --interactive               # answer questions in the terminal
python3 code/triage.py model/example_input.json    # run one JSON input
```

From Python:

```python
import sys
sys.path.insert(0, "naive_bayes_model/code")       # from the project root
from triage import TriageModel

model = TriageModel.load()
result = model.predict({"AGE": 34, "SEX": "F", "fievre": 1})
```

## How it works

```text
 known features ──> Naive Bayes ──> 49 probabilities ──> top pathology + severity
       ^                                   │
       │                                   v
 user's answer <── next question <── information gain over the 5 most likely
```

1. **Input.** The app gives the model a map of features. Turning the user's words into these features is the app's job and is not part of this repository.
2. **Prediction.** Naive Bayes starts from how common each pathology is in the training data. Each known feature then raises or lowers each pathology, based on how often patients with that pathology have the feature.
3. **Severity.** The model does not predict severity. DDXPlus gives each pathology a fixed severity from 1 to 5, and the model returns the level of the top pathology:

   | Output | Meaning | DDXPlus severity | Pathologies |
   |---:|---|---|---:|
   | `1` | severe | 1 or 2 | 17 |
   | `2` | moderate | 3 or 4 | 29 |
   | `3` | mild | 5 | 3 |
4. **Next question.** The model takes the 5 most likely pathologies and picks the question whose answer is expected to separate them best. This measure is called information gain.
5. **Repeat.** Add the answer to the map and call the model again.

### Example

A 34-year-old woman has a fever. These are real outputs of the model:

| Known so far | Top pathology | Probability | Next question |
|---|---|---:|---|
| Fever | URTI (common cold) | 20% | Skin lesions or redness? |
| Fever, no skin problem | URTI (common cold) | 28% | Sore throat? |

### Details that matter

- **Unknown is not "no".** An unknown feature is ignored. With our first model, counting unknown as "no" gave 35% accuracy after 20 questions; ignoring it gave 99%.
- **Follow-up questions wait for their parent.** The model asks where the pain is only after it knows there is pain.
- **Medical history counts.** 113 of the features are antecedents, such as diabetes, smoking or family history.

## Input

The map has 225 features: 110 symptoms, 113 antecedents, age and sex. A missing key counts as `null`.

| Type | Features | Value |
|---|---:|---|
| `binary` | 210 | `1` = yes, `0` = no, `null` = unknown |
| `scale_0_10` | 6 | `0` to `10`, `null` = unknown |
| `choice` | 2 | a value name, `0` = none, `null` = unknown |
| `multi_choice` | 5 | a list of value names, `[]` = none, `null` = unknown |
| `AGE`, `SEX` | 2 | years; `"M"` or `"F"`; `null` = unknown |

```json
{
  "AGE": 34, "SEX": "F",
  "fievre": 1, "toux": 1, "dyspn": 1,
  "douleurxx": 1, "douleurxx_endroitducorps": ["lower chest"], "douleurxx_intens": 6,
  "e10_e11": 0
}
```

This is fever, cough, shortness of breath, and lower chest pain of 6 out of 10, without diabetes. Most keys are short French names from the dataset. To look one up, use [`feature_map.json`](naive_bayes_model/data/feature_map.json), which gives the English question, the type and the allowed values of every key. [`input_template.json`](naive_bayes_model/model/input_template.json) has all the keys set to `null`.

## Output

```json
{
  "pathology": "Pneumonia",
  "severity": 2,
  "probability": 0.9996,
  "next_symptom": "douleurxx_carac",
  "alternatives": [
    {"pathology": "Bronchitis", "severity": 2, "probability": 0.0003},
    "..."
  ]
}
```

- `alternatives` has the next 4 pathologies. Check it for severe ones that are not first.
- `next_symptom` is only the key. Look up its question, type and values in [`feature_map.json`](naive_bayes_model/data/feature_map.json). `model.predict_detailed()` returns them with the key.
- `next_symptom` is `null` when there is nothing left to ask.
- If the user answers "I don't know", leave the feature `null` and pass its key in `asked`, so that the question is not repeated: `model.predict(features, asked=["toux"])`.

## Results

Tested on 3,000 patients from the DDXPlus test set. The model asks its own questions, and the patient's record gives the answers.

| Questions asked | 0 | 1 | 3 | 5 | 10 |
|---|---:|---:|---:|---:|---:|
| **Start from 1 symptom:** right pathology | 33.6% | 51.6% | 80.3% | 90.2% | 98.3% |
| **Start from 1 symptom:** right severity | 56.4% | 70.7% | 90.2% | 95.5% | 99.0% |
| **Start from 5 symptoms:** right pathology | 93.0% | 97.8% | 99.4% | 99.4% | 99.6% |
| **Start from 5 symptoms:** right severity | 96.9% | 98.9% | 99.5% | 99.6% | 99.6% |

Severity is right when the level (severe, moderate or mild) is right. All numbers are in [`triage_metrics.json`](naive_bayes_model/model/triage_metrics.json).

## Limits

- **Real patients will be harder.** The data comes from a rule-based simulator, and the test assumes that every answer is correct.
- **Severe cases can be missed early.** Starting from 1 symptom, the right pathology was missing from the top 3 for 10.5% of severe patients after 3 questions, and for 0.4% after 10.
- **Probabilities are too confident.** With a fever and four "no" answers, the example patient above reaches 97.7% for tuberculosis.
- **Some antecedents weigh too much.** If DDXPlus never gives an antecedent to a pathology, the model almost rules that pathology out. For example, diabetes nearly rules out a common cold.
- **The antecedent names in the symptom tree are a draft.** A clinician needs to review them.
- **Some value names are poor translations** from the dataset, such as "haunting" for a type of pain.

## Repository

| Path | Content |
|---|---|
| [`naive_bayes_model/code/triage.py`](naive_bayes_model/code/triage.py) | The model: prediction, next question, command line. |
| [`naive_bayes_model/code/train_triage.py`](naive_bayes_model/code/train_triage.py) | Training and testing. |
| [`naive_bayes_model/model/`](naive_bayes_model/model/) | The trained model, test results and examples. |
| [`naive_bayes_model/data/feature_map.json`](naive_bayes_model/data/feature_map.json) | Every feature with its question, type and values. |
| [`abstract_tree.html`](abstract_tree.html) | The symptom tree. Download it and open it in a browser. |
| [`code/`](code/) | Scripts that prepare the data and build the tree. |
| [`input/`](input/), [`output/`](output/) | Source files, and the WHO and DDXPlus results. |
| [`docs/DATA_PIPELINE.md`](docs/DATA_PIPELINE.md) | How the data files are built. |
| [`naive_bayes_model/README.md`](naive_bayes_model/README.md) | The first model, and more detail on the current one. |

The other scripts in `naive_bayes_model/code/` belong to the first model and to the comparison with logistic regression and LightGBM. The comparison needs `pip install -r requirements.txt`.

## Train it again

The patient files are too large for GitHub, so download them first.

1. Get the **English** version of DDXPlus. The [DDXPlus repository](https://github.com/mila-iqia/ddxplus) links to it.
2. Unzip the three patient files into `input/`, named `release_train_patients`, `release_validate_patients` and `release_test_patients` (no file extension).
3. Run these commands from the project root:

```bash
python3 code/standardize_patient_evidences.py       # replace the E_xx codes with names
python3 code/build_feature_map.py                   # build the tree and the feature map
python3 naive_bayes_model/code/train_triage.py      # train and test, a few minutes
```

## Sources

- **DDXPlus:** Fansi Tchango et al., [DDXPlus: A New Dataset For Automatic Medical Diagnosis](https://arxiv.org/abs/2205.09148), 2022. Released under CC-BY. Changes made here: the evidence codes are replaced by names, and the question for `obstipation` is corrected, because in the data a "yes" means the patient is *unable* to pass stools or gas.
- **WHO:** the files in `output/WHO/` and the WHO mapping are based on the [Interagency Integrated Triage Tool](https://www.who.int/tools/triage).
