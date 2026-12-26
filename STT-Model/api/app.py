"""Tiny local page for testing the Voice213 KhasbhaSTT API.

Put VOICE213_API_KEY=sk_live_... in a .env file next to this script, then:
    python3 api/app.py   (from STT-Model/; the .env goes in api/)
and open http://localhost:8213
"""
import json
import os
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "8213"))
API_URL = "https://api.voice213.com/api/v1/stt"
MODEL = "khasbha-stt"
MAX_BYTES = 100 * 1024 * 1024  # API limit


def api_key():
    """Read on every request, so editing .env does not need a restart."""
    env_file = HERE / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "VOICE213_API_KEY" and value.strip():
                return value.strip().strip("\"'")
    return os.environ.get("VOICE213_API_KEY", "").strip()


def transcribe(audio, ext, language, dialect):
    """Send audio to Voice213; return (http_status, response_dict)."""
    boundary = uuid.uuid4().hex
    fields = {"model": MODEL, "language": language}
    if language == "ar":
        fields["dialect"] = dialect
    body = b"".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, v in fields.items()
    )
    body += (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
        f'filename="audio.{ext}"\r\nContent-Type: application/octet-stream\r\n\r\n'
    ).encode() + audio + f"\r\n--{boundary}--\r\n".encode()

    request = urllib.request.Request(API_URL, data=body, headers={
        "Authorization": f"Bearer {api_key()}",
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "User-Agent": "stt-test/1.0",
    })
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    except OSError as e:
        return 502, {"error": "NETWORK", "message": f"Could not reach Voice213: {e}"}
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, {"error": "NOT_JSON", "message": raw.decode(errors="replace")[:500]}


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, content_type="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self.reply(200, (HERE / "index.html").read_bytes(), "text/html")
        else:
            self.reply(404, {"error": "NOT_FOUND"})

    def do_POST(self):
        self.close_connection = True
        url = urlsplit(self.path)
        if url.path != "/transcribe":
            return self.reply(404, {"error": "NOT_FOUND"})
        # Only this page may spend the key's credit, not other sites open in the browser.
        if self.headers.get("Origin") not in (f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}"):
            return self.reply(403, {"error": "BAD_ORIGIN", "message": "Open the page from localhost."})
        if not api_key():
            return self.reply(400, {"error": "NO_KEY", "message": "Add VOICE213_API_KEY=... to the .env file."})
        size = int(self.headers.get("Content-Length") or 0)
        if not 0 < size <= MAX_BYTES:
            return self.reply(413, {"error": "BAD_SIZE", "message": "Audio must be between 1 byte and 100 MB."})

        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        ext = query.get("ext", "")
        language, dialect = query.get("language", "ar"), query.get("dialect", "algerian")
        if not (ext.isalnum() and language.isalnum() and dialect.isalnum()):
            return self.reply(400, {"error": "BAD_OPTION", "message": "Invalid file extension, language or dialect."})
        self.reply(*transcribe(self.rfile.read(size), ext, language, dialect))


if __name__ == "__main__":
    print(f"Open http://localhost:{PORT}  (Ctrl+C to stop)")
    if not api_key():
        print("No API key yet: add VOICE213_API_KEY=... to", HERE / ".env")
    try:
        ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
