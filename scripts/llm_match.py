#!/usr/bin/env python3
"""Find the symptom keys of the lexicon in a free text with an LLM.

The model receives the symptom list (key, English label and the forms in all
languages) and the user text. It returns only keys from the list, with the
exact words of the text that express each symptom. Unlike the direct and fuzzy
matchers, an LLM can match a paraphrase ("my throat is killing me") and see
negation ("pas de fievre" is not a fever).

Providers:
  claude  Anthropic API, model claude-opus-5-5.
          Credentials: `ant auth login`, or set ANTHROPIC_API_KEY.
  groq    Groq API (OpenAI-compatible), model GROQ_MODEL
          (default openai/gpt-oss-120b). Credentials: GROQ_API_KEY.
          If Groq answers "request too large" (free-tier token limit), the
          request is sent again with a short list (key and label only).

Keys are read from the environment, or from the project file `.env`
(KEY=value lines). `.env` must stay out of git.

Usage:
  python3 scripts/llm_match.py --provider groq --text "3andi k7a w ma n9derch ntnaffes"
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LEXICON = PROJECT_ROOT / "results/lexicon/lexicon.json"
ENV_FILE = PROJECT_ROOT / ".env"
CLAUDE_MODEL = "claude-opus-5-5"
GROQ_MODEL = "openai/gpt-oss-120b"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
LANGS = ["en", "fr", "ar", "dz_ar", "dz_lat", "other"]

INSTRUCTIONS = """You extract symptoms from a patient's message for a triage assistant.
The message can mix English, French, Modern Standard Arabic and Algerian Darija
(Arabic script or Latin script with digits, for example 7=ح, 3=ع, 9=ق, 5=خ).

Rules:
- Report only symptoms from the SYMPTOM LIST below. Use the key exactly as written.
- The listed forms are examples, not the only accepted wording. Match paraphrases,
  misspellings, slang and other dialect spellings if the meaning is the same.
- For each symptom, copy the exact words of the message that express it into `text`,
  character for character, with no change of spelling, case or accents.
- Set `negated` to true if the patient says the symptom is absent
  ("pas de fievre", "no cough", "ma 3andich l7ma").
- The words after "means NO:" in the list are phrases for the opposite of the key.
  If the message says one of them, report the key with `negated` true. For example,
  "can't pass gas" is `obstipation` (able to pass stool or gas) with `negated` true.
- If a specific key fits (for example a sore throat), report the specific key, not
  also the general key (pain), unless the message also states the general one.
- Do not report a symptom that is only a possibility, a question or a symptom of
  another person. Do not guess. If no symptom is present, return an empty list.
- `lang` is the language of `text`: en, fr, ar, dz_ar (Darija in Arabic script),
  dz_lat (Darija in Latin script) or other.
"""

NO_CLAUDE_CREDENTIALS = ("No Claude credentials. Run `ant auth login`, or set ANTHROPIC_API_KEY, "
                         "then restart the server.")
NO_GROQ_KEY = ("No GROQ_API_KEY. Put GROQ_API_KEY=... in the project .env file, or export it "
               "in the terminal, then restart the server.")


def load_env(path: Path = ENV_FILE) -> None:
    """Read KEY=value lines of .env. A variable already set is not changed."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip().removeprefix("export ").strip(), value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class LLMMatch:
    key: str
    label_en: str
    text: str
    start: int
    end: int
    negated: bool
    lang: str


def symptom_list(lexicon: dict, with_forms: bool = True) -> str:
    """One line per key: key | English label | forms in all languages."""
    lines = []
    for key in sorted(lexicon["keys"]):
        entry = lexicon["keys"][key]
        line = f"{key} | {entry.get('label_en') or key}"
        if with_forms:
            line += " | " + "; ".join(f for items in entry["forms"].values() for f in items)
            opposite = [f for items in entry.get("negated_forms", {}).values() for f in items]
            if opposite:
                line += " | means NO: " + "; ".join(opposite)
        lines.append(line)
    return "\n".join(lines)


def system_prompt(lexicon: dict, with_forms: bool = True) -> str:
    head = "key | label | forms" if with_forms else "key | label"
    return INSTRUCTIONS + f"\nSYMPTOM LIST ({head}):\n" + symptom_list(lexicon, with_forms)


def output_schema(keys: list[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "symptoms": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "key": {"type": "string", "enum": keys},
                        "text": {"type": "string"},
                        "negated": {"type": "boolean"},
                        "lang": {"type": "string", "enum": LANGS},
                    },
                    "required": ["key", "text", "negated", "lang"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["symptoms"],
        "additionalProperties": False,
    }


def locate(text: str, span: str, taken: set[int]) -> tuple[int, int]:
    """Character offsets of span in text; (-1, -1) if the model changed the words."""
    for pattern in (re.escape(span), re.escape(span).replace(r"\ ", r"\s+")):
        for m in re.finditer(pattern, text, flags=re.IGNORECASE):
            if m.start() not in taken:
                taken.add(m.start())
                return m.start(), m.end()
    return -1, -1


# ---- providers ------------------------------------------------------------
# Each provider returns the JSON text of the answer: {"symptoms": [...]}.

class ClaudeProvider:
    name = "claude"

    def __init__(self, lexicon: dict, schema: dict, model: str = CLAUDE_MODEL) -> None:
        import anthropic  # only needed for this provider

        self.anthropic = anthropic
        self.model = model
        self.system = system_prompt(lexicon)
        self.schema = schema
        self.client = anthropic.Anthropic()
        self.note = ""

    def ask(self, text: str) -> str:
        a = self.anthropic
        try:
            response = self.client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                # The symptom list is the same for every call: cache it.
                system=[{"type": "text", "text": self.system,
                         "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": f"<message>\n{text}\n</message>"}],
                output_config={"effort": "medium",
                               "format": {"type": "json_schema", "schema": self.schema}},
                # If a safety classifier declines, the API retries on a fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except TypeError as e:  # raised by the SDK when no credential is found
            if "authentication" not in str(e):
                raise
            raise RuntimeError(NO_CLAUDE_CREDENTIALS) from e
        except a.AuthenticationError as e:
            raise RuntimeError(NO_CLAUDE_CREDENTIALS + f" ({e.message})") from e
        except a.RateLimitError as e:
            raise RuntimeError("Rate limited by the Claude API after retries. Try again later.") from e
        except a.APIStatusError as e:
            raise RuntimeError(f"Claude API error {e.status_code}: {e.message}") from e
        except a.APIConnectionError as e:
            raise RuntimeError("Cannot reach the Claude API. Check the network.") from e
        if response.stop_reason == "refusal":
            raise RuntimeError("Claude declined this text (stop_reason: refusal).")
        if response.stop_reason == "max_tokens":
            raise RuntimeError("The answer was cut off (max_tokens).")
        return next(b.text for b in response.content if b.type == "text")


class GroqError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"Groq API error {status}: {message}")
        self.status, self.message = status, message


class GroqProvider:
    name = "groq"

    def __init__(self, lexicon: dict, schema: dict, model: str | None = None) -> None:
        load_env()
        self.key = os.environ.get("GROQ_API_KEY", "").strip()
        if not self.key or self.key.startswith("put_your"):
            raise RuntimeError(NO_GROQ_KEY)
        self.model = model or os.environ.get("GROQ_MODEL") or GROQ_MODEL
        self.url = os.environ.get("GROQ_URL", GROQ_URL)
        self.full = system_prompt(lexicon, with_forms=True)
        self.short = system_prompt(lexicon, with_forms=False)
        self.schema = schema
        self.use_short = False  # becomes True after one "request too large"
        self.strict = True      # becomes False if the model rejects json_schema
        self.note = ""

    def _post(self, body: dict) -> dict:
        request = urllib.request.Request(
            self.url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), method="POST",
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
                     "Accept": "application/json", "User-Agent": "symptom-matcher/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            try:
                message = json.loads(raw)["error"]["message"]
            except (ValueError, KeyError, TypeError):
                message = raw[:500]
            raise GroqError(e.code, message) from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"Cannot reach the Groq API: {e.reason}") from e

    def _body(self, text: str) -> dict:
        system = self.short if self.use_short else self.full
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": f"<message>\n{text}\n</message>"}],
            "temperature": 0,
            "max_completion_tokens": 4096,
        }
        if self.model.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = "medium"
        if self.strict:
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "symptoms", "schema": self.schema, "strict": True}}
        else:
            body["messages"][0]["content"] += (
                "\n\nReturn one JSON object only, matching this JSON schema:\n"
                + json.dumps(self.schema, ensure_ascii=False))
            body["response_format"] = {"type": "json_object"}
        return body

    def ask(self, text: str) -> str:
        for _ in range(3):
            try:
                data = self._post(self._body(text))
                break
            except GroqError as e:
                low = e.message.lower()
                if e.status == 401:
                    raise RuntimeError("Groq rejected the key (401). Check GROQ_API_KEY.") from e
                if (e.status == 413 or "too large" in low) and not self.use_short:
                    self.use_short = True  # free-tier token limit: send key + label only
                    continue
                if e.status == 400 and self.strict and ("json_schema" in low or "response_format" in low):
                    self.strict = False    # this model has no strict JSON schema mode
                    continue
                if e.status == 429:
                    raise RuntimeError(f"Groq rate limit: {e.message}") from e
                raise
        else:
            raise RuntimeError("Groq request failed after retries.")
        self.note = "short list (key + label)" if self.use_short else "full list"
        try:
            choice = data["choices"][0]
            content = choice["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise RuntimeError(f"Unexpected Groq response: {str(data)[:300]}") from e
        if choice.get("finish_reason") == "length":
            raise RuntimeError("The Groq answer was cut off (max_completion_tokens).")
        if not content:
            raise RuntimeError("Empty Groq answer.")
        return content


PROVIDERS = {"claude": ClaudeProvider, "groq": GroqProvider}


class LLMMatcher:
    def __init__(self, lexicon: dict, provider: str = "claude", model: str | None = None) -> None:
        self.labels = {k: e.get("label_en") or k for k, e in lexicon["keys"].items()}
        schema = output_schema(sorted(lexicon["keys"]))
        cls = PROVIDERS[provider]
        self.provider = cls(lexicon, schema, model) if model else cls(lexicon, schema)

    @classmethod
    def from_file(cls, path: Path = LEXICON, provider: str = "claude",
                  model: str | None = None) -> "LLMMatcher":
        with open(path, encoding="utf-8") as fh:
            return cls(json.load(fh), provider=provider, model=model)

    def match(self, text: str) -> list[LLMMatch]:
        if not text.strip():
            return []
        raw = self.provider.ask(text)
        try:
            found = json.loads(raw)["symptoms"]
        except (ValueError, KeyError, TypeError) as e:
            raise RuntimeError(f"The model did not return the expected JSON: {raw[:300]}") from e
        out, taken, seen = [], set(), set()
        for item in found:
            if not isinstance(item, dict):
                continue
            key, span = item.get("key"), str(item.get("text", ""))
            if key not in self.labels or (key, span) in seen:  # only keys of the lexicon
                continue
            seen.add((key, span))
            start, end = locate(text, span, taken) if span else (-1, -1)
            lang = item.get("lang") if item.get("lang") in LANGS else "other"
            out.append(LLMMatch(key, self.labels[key], span, start, end,
                                bool(item.get("negated", False)), lang))
        return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--text", required=True)
    parser.add_argument("--provider", choices=sorted(PROVIDERS), default="claude")
    parser.add_argument("--model", default=None)
    args = parser.parse_args()
    matcher = LLMMatcher.from_file(provider=args.provider, model=args.model)
    for m in matcher.match(args.text):
        print(json.dumps(asdict(m), ensure_ascii=False))
    note = getattr(matcher.provider, "note", "")
    if note:
        print(f"({matcher.provider.name}: {note})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
