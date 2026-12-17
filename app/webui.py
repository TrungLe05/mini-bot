"""Small local web UI for asking the selected AI support knowledge base."""
import json
import logging
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")
WEB_DIR = ROOT / "web"
log = logging.getLogger(__name__)


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body, content_type):
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        if urlparse(self.path).path not in ("/", "/index.html"):
            self._send(404, "Not found", "text/plain; charset=utf-8")
            return
        self._send(200, (WEB_DIR / "index.html").read_text(encoding="utf-8"),
                   "text/html; charset=utf-8")

    def do_POST(self):
        if urlparse(self.path).path != "/api/ask":
            self._send(404, '{"error":"Not found"}', "application/json; charset=utf-8")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 12_000:
                raise ValueError("Question must be between 1 and 12000 bytes.")
            payload = json.loads(self.rfile.read(length))
            question = str(payload.get("question", "")).strip()
            if not question or len(question) > 2000:
                raise ValueError("Enter a question (maximum 2000 characters).")
            from app.ask import answer_question
            result = answer_question(question)
            self._send(200, json.dumps(result), "application/json; charset=utf-8")
        except ValueError as exc:
            self._send(400, json.dumps({"error": str(exc)}), "application/json; charset=utf-8")
        except Exception as exc:
            log.exception("AI question failed")
            self._send(502, json.dumps({"error": str(exc)}),
                       "application/json; charset=utf-8")

    def log_message(self, fmt, *args):
        log.info("%s - %s", self.address_string(), fmt % args)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    host = os.getenv("WEB_HOST", "127.0.0.1")
    port = int(os.getenv("PORT", os.getenv("WEB_PORT", "8000")))
    server = ThreadingHTTPServer((host, port), Handler)
    log.info("OptiBot UI ready at http://%s:%d", host, port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("Stopping OptiBot UI")
    finally:
        server.server_close()
