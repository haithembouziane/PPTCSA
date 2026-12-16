#!/usr/bin/env python3
"""Web interface for human review of the multilingual symptom lexicon.

Start the server, then open the address in a browser:

    python3 scripts/review_lexicon.py
    # open http://127.0.0.1:8765

Each entry (symptom key, value, scale bucket, side, body part) shows its forms
in the five languages. A reviewer can change the forms, set a status
(pending / approved / needs_work) and write a note.

Save does these steps:
  1. Rewrite only the changed language lines of the YAML source. Comments and
     layout stay the same.
  2. Parse the file again and compare with the submitted forms. If they are
     different, the old file is put back and the save fails.
  3. Copy the old file to review/snapshots/ (full-file backup).
  4. Append one version record to review/review_log.jsonl
     (reviewer, time, status, note, forms before and after).
  5. Run experiments/E04_symptom_lexicon/build_lexicon.py and return its result.

The log is the version history. Version 0 is the draft before any review.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCHEMA = PROJECT_ROOT / "results/symptoms/symptoms.json"
EVIDENCES = PROJECT_ROOT / "data/release_evidences.json"
BUILD_SCRIPT = PROJECT_ROOT / "experiments/E04_symptom_lexicon/build_lexicon.py"
HTML_FILE = Path(__file__).with_name("review_lexicon.html")

FILES = ["keys_ddxplus.yaml", "keys_who.yaml", "values.yaml", "body_parts.yaml"]
LANGS = ["en", "fr", "ar", "dz_ar", "dz_lat"]
STATUSES = ["pending", "approved", "needs_work"]
CODE_RE = re.compile(r"\((V_\d+)\)\s*$")
LOCK = threading.Lock()


class Store:
    """Read and write the YAML sources and the review log."""

    def __init__(self, source_dir: Path, review_dir: Path, build_out: Path) -> None:
        self.source_dir = source_dir
        self.review_dir = review_dir
        self.build_out = build_out
        self.log_path = review_dir / "review_log.jsonl"
        self.snap_dir = review_dir / "snapshots"
        self.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        self.meanings = self._code_meanings()

    # ---- reference data ---------------------------------------------------
    @staticmethod
    def _code_meanings() -> dict[str, dict[str, str]]:
        if not EVIDENCES.exists():
            return {}
        out = {}
        for ev in json.loads(EVIDENCES.read_text(encoding="utf-8")).values():
            for code, m in ev["value_meaning"].items():
                out[code] = {"en": m.get("en", ""), "fr": m.get("fr", "")}
        return out

    def _meaning(self, code: str) -> str:
        m = self.meanings.get(code)
        return f"{code}: {m['en']} / {m['fr']}" if m else code

    # ---- entries ------------------------------------------------------------
    def _load(self, file: str) -> dict:
        return yaml.safe_load((self.source_dir / file).read_text(encoding="utf-8"))

    @staticmethod
    def _walk(node, path):
        if isinstance(node, dict):
            if any(lang in node for lang in LANGS):
                yield path, node
                if isinstance(node.get("negated"), dict):
                    yield path + ["negated"], node["negated"]
                return
            for key, value in node.items():
                yield from Store._walk(value, path + [str(key)])

    @staticmethod
    def entry_id(file: str, path: list[str]) -> str:
        return f"{file}::{'/'.join(path)}"

    @staticmethod
    def parse_id(entry_id: str) -> tuple[str, list[str]]:
        file, _, rest = entry_id.partition("::")
        if file not in FILES or not rest:
            raise ValueError(f"bad entry id: {entry_id}")
        return file, rest.split("/")

    @staticmethod
    def _section(file: str, path: list[str]) -> str:
        return {
            "keys_ddxplus.yaml": "DDXPlus symptoms",
            "keys_who.yaml": "WHO symptoms",
            "body_parts.yaml": "Body parts",
        }.get(file) or {
            "scale_families": "Scales",
            "symptom_values": "Yes/No values",
            "values": "Value labels",
            "sides": "Sides",
        }.get(path[0], path[0])

    def _title(self, file: str, path: list[str], entry: dict) -> str:
        label = entry.get("label")
        name = " / ".join(path[1:]) if file == "values.yaml" else " / ".join(path)
        if file == "values.yaml" and path[0] == "values":
            label = label or self.meanings.get(path[1], {}).get("en")
        return f"{name} — {label}" if label and label != name else name

    def history(self) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        if self.log_path.exists():
            for line in self.log_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    out.setdefault(rec["id"], []).append(rec)
        return out

    def list_entries(self) -> list[dict]:
        hist = self.history()
        rows = []
        for file in FILES:
            for path, entry in self._walk(self._load(file), []):
                eid = self.entry_id(file, path)
                last = (hist.get(eid) or [None])[-1]
                rows.append({
                    "id": eid,
                    "section": self._section(file, path),
                    "title": self._title(file, path, entry),
                    "status": last["status"] if last else "pending",
                    "version": last["version"] if last else 0,
                    "reviewer": last["reviewer"] if last else None,
                })
        return rows

    def _facts(self, file: str, path: list[str], entry: dict) -> list[list[str]]:
        facts = []
        if file.startswith("keys_"):
            spec = self.schema.get(path[0], {})
            facts += [
                ["Key", path[0]],
                ["Label", entry.get("label", path[0])],
                ["Type", str(spec.get("type"))],
                ["Source", spec.get("source", "DDXPlus")],
                ["Evidence", str(spec.get("evidence_code"))],
                ["Question (en)", str(spec.get("question_en"))],
                ["Question (fr)", str(spec.get("question_fr"))],
            ]
            if spec.get("question_en_dataset"):
                facts.append(["Dataset question (en)", spec["question_en_dataset"]])
            if spec.get("note"):
                facts.append(["Note", spec["note"]])
            if spec.get("values"):
                vals = spec["values"]
                shown = ", ".join(vals[:15]) + (f" … (+{len(vals) - 15})" if len(vals) > 15 else "")
                facts.append(["Allowed values", shown])
        elif file == "body_parts.yaml":
            for side in ("L", "R", "any"):
                codes = entry.get(side)
                if codes:
                    codes = codes if isinstance(codes, list) else [codes]
                    facts.append([f"Codes {side}", "; ".join(self._meaning(c) for c in codes)])
            if entry.get("generic"):
                facts.append(["Generic", "yes: maps to several candidate codes"])
            if entry.get("dataset_en"):
                facts.append(["Dataset label", entry["dataset_en"]])
        else:
            kind = path[0]
            if kind == "values":
                facts += [["Code", self._meaning(path[1])],
                          ["Dataset label", str(entry.get("dataset_en"))],
                          ["Corrected label", str(entry.get("label"))]]
            elif kind == "symptom_values":
                spec = self.schema.get(path[1], {})
                facts += [["Symptom", path[1]],
                          ["Question (en)", str(spec.get("question_en"))],
                          ["Value", self._meaning(path[2])]]
            elif kind == "scale_families":
                values = self._load("values.yaml")
                fam = values["scale_families"][path[1]]
                rng = values["buckets"].get(path[2])
                facts += [["Scale family", path[1]],
                          ["Bucket", f"{path[2]} = {rng[0]}-{rng[1]} on 0-10" if rng else path[2]],
                          ["Symptoms", ", ".join(fam["symptoms"])]]
                for sym in fam["symptoms"]:
                    facts.append([f"Question {sym}", str(self.schema.get(sym, {}).get("question_en"))])
            elif kind == "sides":
                facts.append(["Side", {"L": "left", "R": "right"}.get(path[1], path[1])])
        return facts

    def get_entry(self, entry_id: str) -> dict:
        file, path = self.parse_id(entry_id)
        entry = self._get(self._load(file), path)
        hist = self.history().get(entry_id, [])
        last = hist[-1] if hist else None
        return {
            "id": entry_id,
            "section": self._section(file, path),
            "title": self._title(file, path, entry),
            "forms": {lang: list(entry.get(lang) or []) for lang in LANGS},
            "facts": self._facts(file, path, entry),
            "history": hist,
            "status": last["status"] if last else "pending",
            "version": last["version"] if last else 0,
        }

    @staticmethod
    def _get(data: dict, path: list[str]) -> dict:
        node = data
        for key in path:
            if not isinstance(node, dict) or key not in node:
                raise KeyError("/".join(path))
            node = node[key]
        return node

    # ---- save ---------------------------------------------------------------
    @staticmethod
    def clean(forms) -> list[str]:
        if not isinstance(forms, list):
            raise ValueError("forms must be a list")
        out, seen = [], set()
        for form in forms:
            if not isinstance(form, str):
                raise ValueError(f"form {form!r} is not text")
            form = " ".join(form.split())
            if form and form.lower() not in seen:
                seen.add(form.lower())
                out.append(form)
        return out

    def save(self, payload: dict) -> dict:
        entry_id = payload.get("id", "")
        file, path = self.parse_id(entry_id)
        reviewer = str(payload.get("reviewer", "")).strip()
        status = payload.get("status")
        note = str(payload.get("note", "")).strip()
        if not reviewer:
            raise ValueError("reviewer name is required")
        if status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        new_forms = {lang: self.clean(payload.get("forms", {}).get(lang, [])) for lang in LANGS}

        with LOCK:
            src = self.source_dir / file
            old_text = src.read_text(encoding="utf-8")
            old_entry = self._get(yaml.safe_load(old_text), path)
            before = {lang: list(old_entry.get(lang) or []) for lang in LANGS}
            changed = [lang for lang in LANGS if before[lang] != new_forms[lang]]

            if changed:
                new_text = replace_forms(old_text, path, {l: new_forms[l] for l in changed})
                check = self._get(yaml.safe_load(new_text), path)
                for lang in LANGS:
                    if list(check.get(lang) or []) != new_forms[lang]:
                        raise RuntimeError(f"verification failed for `{lang}`; file not changed")
                stamp = dt.datetime.now().strftime("%Y%m%dT%H%M%S%f")
                snap = self.snap_dir / src.stem / f"{stamp}.yaml"
                snap.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, snap)
                src.write_text(new_text, encoding="utf-8")
            else:
                snap = None

            hist = self.history().get(entry_id, [])
            record = {
                "id": entry_id,
                "version": (hist[-1]["version"] if hist else 0) + 1,
                "time": dt.datetime.now().isoformat(timespec="seconds"),
                "reviewer": reviewer,
                "status": status,
                "note": note,
                "changed": changed,
                "before": before,
                "after": new_forms,
                "snapshot": snap.relative_to(self.review_dir).as_posix() if snap else None,
            }
            self.review_dir.mkdir(parents=True, exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")

            build = self.run_build() if changed else {"ok": True, "output": "no form change; build not run"}
        return {"record": record, "build": build}

    def run_build(self) -> dict:
        proc = subprocess.run(
            [sys.executable, str(BUILD_SCRIPT),
             "--source-dir", str(self.source_dir), "--out-dir", str(self.build_out)],
            capture_output=True, text=True, cwd=PROJECT_ROOT,
        )
        return {"ok": proc.returncode == 0,
                "output": (proc.stdout + proc.stderr).strip()[-3000:]}


# ---- YAML line editing ------------------------------------------------------
_FLOW_UNSAFE = re.compile(r"[,\[\]{}]|: |\s#|:$|^[\s\-?:#&*!|>'\"%@`]|\s$")


def yaml_item(text: str) -> str:
    """Return a flow-list item. Quote it when a plain scalar is not safe."""
    if not _FLOW_UNSAFE.search(text):
        try:
            if yaml.safe_load(f"[{text}]") == [text]:
                return text
        except yaml.YAMLError:
            pass
    return json.dumps(text, ensure_ascii=False)


def replace_forms(text: str, path: list[str], forms: dict[str, list[str]]) -> str:
    """Replace `lang: [...]` lines of one entry. Keep all other lines."""
    lines = text.split("\n")
    start, end, indent = 0, len(lines), -2
    for key in path:
        indent += 2
        pat = re.compile("^" + " " * indent + re.escape(key) + r"\s*:")
        for i in range(start, end):
            if pat.match(lines[i]):
                break
        else:
            raise KeyError(f"`{'/'.join(path)}` not found in the YAML text")
        j = i + 1
        while j < end:
            line = lines[j]
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and len(line) - len(line.lstrip()) <= indent:
                break
            j += 1
        start, end = i + 1, j

    child = " " * (indent + 2)
    lang_pat = re.compile("^" + child + r"(en|fr|ar|dz_ar|dz_lat)\s*:")
    found = {}
    for k in range(start, end):
        m = lang_pat.match(lines[k])
        if m:
            found[m.group(1)] = k

    def render(lang: str) -> str:
        return f"{child}{lang}: [{', '.join(yaml_item(f) for f in forms[lang])}]"

    for lang in forms:
        if lang in found:
            lines[found[lang]] = render(lang)
    missing = [lang for lang in LANGS if lang in forms and lang not in found]
    if missing:
        if found:
            pos = max(found.values()) + 1
        else:
            pos = end
            while pos > start and not lines[pos - 1].strip():
                pos -= 1
        for offset, lang in enumerate(missing):
            lines.insert(pos + offset, render(lang))
    return "\n".join(lines)


# ---- HTTP ---------------------------------------------------------------------
def make_handler(store: Store):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # keep the console quiet
            pass

        def _send(self, code: int, body, ctype="application/json") -> None:
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            url = urlparse(self.path)
            try:
                if url.path == "/":
                    self._send(200, HTML_FILE.read_bytes(), "text/html")
                elif url.path == "/api/entries":
                    self._send(200, store.list_entries())
                elif url.path == "/api/entry":
                    entry_id = parse_qs(url.query).get("id", [""])[0]
                    self._send(200, store.get_entry(entry_id))
                else:
                    self._send(404, {"error": "not found"})
            except (KeyError, ValueError) as exc:
                self._send(400, {"error": str(exc)})

        def do_POST(self):
            if urlparse(self.path).path != "/api/save":
                return self._send(404, {"error": "not found"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                payload = json.loads(self.rfile.read(length) or b"{}")
                self._send(200, store.save(payload))
            except (KeyError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
                self._send(400, {"error": str(exc)})

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--source-dir", type=Path, default=PROJECT_ROOT / "experiments/E04_symptom_lexicon/source")
    parser.add_argument("--review-dir", type=Path, default=PROJECT_ROOT / "results/lexicon/review")
    parser.add_argument("--build-out", type=Path, default=PROJECT_ROOT / "results/lexicon",
                        help="output folder for lexicon.json after each save")
    args = parser.parse_args()

    store = Store(args.source_dir, args.review_dir, args.build_out)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(store))
    print(f"Lexicon review: http://{args.host}:{args.port}  (Ctrl+C to stop)")
    print(f"  sources: {args.source_dir}\n  history: {args.review_dir}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
