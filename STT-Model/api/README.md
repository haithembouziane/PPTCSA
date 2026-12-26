# API approach: Voice213 KhasbhaSTT

A small local page for testing the hosted Voice213 `khasbha-stt` model.
It uses only the Python standard library.

1. Put `VOICE213_API_KEY=sk_live_...` in `api/.env` (git ignores it).
2. From `STT-Model/`, run `python3 api/app.py`.
3. Open http://localhost:8213, record or upload audio, and read the transcript.
