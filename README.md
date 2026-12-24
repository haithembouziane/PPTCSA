# Seha Orientation

Academic multilingual triage prototype. It is not a clinically validated service and does not diagnose or prescribe.

## Assessment flow

1. The patient enters a text description. The initial text-to-symptom extraction component is **not implemented yet**. The conversation handler accepts optional canonical labels for this future integration, but the current home form only passes the text; the initial API request therefore has no extracted symptoms and the model starts its question loop without them.
2. The voice-to-text component is also **not implemented yet**. The microphone controls are placeholders. The planned path is voice transcription, then text-to-symptom extraction, then the same assessment flow as typed input.
3. The web app sends canonical symptom labels, prior yes/no answers, and the selected language to `POST /api/triage/turn`. `symptom_questions.json` is the shared symptom catalog used by the app, triage rules, and model adapter.
4. The orchestrator validates the labels and checks the WHO rules first. A matching Red rule immediately returns Emergency without calling the model. Otherwise, the DDXPlus Naive Bayes adapter receives the catalog feature vector (`1` present, `0` absent, `None` unknown), limited to its supported binary features. Any matched Yellow/Green rule is combined with the eventual model decision using the more urgent outcome.
5. If the model is not confident enough (current threshold: 0.8), it selects the next symptom by information gain. The backend returns its localized catalog question. The app submits the patient's yes/no answer with the previous answers and repeats the request. If no safe supported question is available, the result is `needs_review`; the app does not guess an orientation from the patient's raw text.
6. A confident model result maps severity 1 to Emergency, 2 to Consultation, and 3 to Self-Care. A completed Emergency result is shown immediately. Consultation links to provider search and the backend appointment-request flow. Self-Care can return localized advice from `knowledge/self_care_guidance.json`; advice is only returned for a completed Self-Care result and a supported symptom group.

## Appointment requests

The consultation screen leads to provider search, available-slot selection, and `POST /api/appointments`. The current backend creates a clearly labelled **simulated pending request**; it does not book or confirm a real appointment with a clinic.

## Project layout

```text
chatbot.py                      WHO triage CLI
orchestrator.py                 rule checks and model-driven turn evaluation
symptom_questions.json          canonical symptom catalog and localized questions
knowledge/
  symptoms.py                   shared catalog and rule-label validation
  triage_rules.json             WHO IITT triage rules
  self_care.py                  localized self-care guidance selector
  self_care_guidance.json       sourced advice, escalation signs, and match rules
naive_bayes_model/
  code/triage.py                bundled model inference
  data/feature_map.json         model feature definitions
  model/triage_model.json       trained model
web-app/
  backend/                      FastAPI triage and simulated appointment API
  frontend/                     React app, chat loop, and result screens
tests/                          CLI and orchestrator tests
```

## Run and test

From the project root:

```bash
python3 chatbot.py --validate
python3 -m unittest discover -s tests -v
```

Backend tests: `cd web-app/backend && python -m pytest tests/test_api.py -q`.
Frontend build: `cd web-app/frontend && npm ci && npm run build`.
Start the backend from `web-app/backend` with `python -m uvicorn app.main:app --reload --port 8001`; configure `DATABASE_URL` and apply its Alembic migrations first. Start the frontend from `web-app/frontend` with `npm run dev`.

## Self-care sources and limits

The first-release advice covers cold-like symptoms, diarrhoea/nausea, and headache. It is available in Arabic, Algerian Darija, and French. Medication and dosing advice are omitted because the app does not collect the information needed to tailor them. If a symptom group has no matching guidance, the app provides no specific treatment advice.

- NHS, [Common cold](https://www.nhs.uk/conditions/common-cold/) — home treatment and when to seek help (page last reviewed 22 March 2024).
- NHS, [Diarrhoea and vomiting](https://www.nhs.uk/symptoms/diarrhoea-and-vomiting/) — home treatment and urgent warning signs (page last reviewed 21 December 2023).
- NHS, [Headaches](https://www.nhs.uk/symptoms/headaches/) — self-care and when to seek medical help (page last reviewed 17 April 2024).

The NHS pages describe UK care pathways; the app directs users to local medical help instead of repeating NHS phone numbers. Translations are for accessibility and do not imply clinical review or endorsement by the NHS. The model, severity mapping, triage rules, and guidance all require appropriate clinical validation before real-world use.
