#!/usr/bin/env python3
"""Web interface to extract symptoms from a text with one of four methods.

    python3 scripts/symptom_app.py
    # open http://127.0.0.1:8766

Methods:
  direct  exact lexicon forms (scripts/direct_match.py)
  fuzzy   lexicon forms with spelling errors and Arabizi variants
  claude  Claude reads the text and the symptom list (scripts/llm_match.py).
          Needs `ant auth login` or ANTHROPIC_API_KEY. Each request is billed.
  groq    the same with a Groq model (GROQ_MODEL, default openai/gpt-oss-120b).
          Needs GROQ_API_KEY in the environment or in the project .env file.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import direct_match  # noqa: E402

HTML_FILE = Path(__file__).with_name("symptom_app.html")
MAX_CHARS = 5000


def no(match) -> str:
    return "negated · " if match.negated else ""


class Methods:
    def __init__(self, lexicon: Path) -> None:
        with open(lexicon, encoding="utf-8") as fh:
            self.lexicon = json.load(fh)
        self.direct = direct_match.Matcher(self.lexicon)
        self.fuzzy = direct_match.Matcher(self.lexicon, fuzzy=True)
        self._llm: dict = {}
        self._lock = threading.Lock()

    def llm(self, provider: str):
        with self._lock:
            if provider not in self._llm:
                import llm_match
                self._llm[provider] = llm_match.LLMMatcher(self.lexicon, provider=provider)
            return self._llm[provider]

    def run(self, method: str, text: str) -> list[dict]:
        if method == "direct":
            found = [asdict(m) | {"how": no(m) + "exact"} for m in self.direct.match(text)]
        elif method == "fuzzy":
            found = [asdict(m) | {"how": no(m) + (f"fuzzy ~ {m.form}" if m.fuzzy else "exact")}
                     for m in self.fuzzy.match(text)]
        elif method in ("claude", "groq"):
            matcher = self.llm(method)
            matches = matcher.match(text)
            note = getattr(matcher.provider, "note", "")  # set by the last request
            extra = (f" · {matcher.provider.model}" if method == "groq" else "") \
                + (f" · {note}" if note and note != "full list" else "")
            found = [asdict(m) | {"how": ("negated" if m.negated else "present") + extra}
                     for m in matches]
        else:
            raise ValueError(f"unknown method {method!r}")
        return found


def make_handler(methods: Methods):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # one short line per request
            sys.stderr.write("%s %s\n" % (self.command, self.path))

        def send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, code: int, data: dict) -> None:
            self.send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                      "application/json; charset=utf-8")

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self.send(200, HTML_FILE.read_bytes(), "text/html; charset=utf-8")
            else:
                self.send_json(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/api/extract":
                return self.send_json(404, {"error": "not found"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length) or b"{}")
                text = str(body.get("text", ""))[:MAX_CHARS]
                method = str(body.get("method", "direct"))
                t0 = time.perf_counter()
                found = methods.run(method, text)
                ms = round((time.perf_counter() - t0) * 1000)
                self.send_json(200, {"method": method, "text": text,
                                     "matches": found, "ms": ms})
            except ValueError as e:
                self.send_json(400, {"error": str(e)})
            except Exception as e:  # shown in the page, e.g. missing credentials
                self.send_json(500, {"error": f"{type(e).__name__}: {e}"})

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--lexicon", type=Path, default=direct_match.LEXICON)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(Methods(args.lexicon)))
    print(f"Open http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
