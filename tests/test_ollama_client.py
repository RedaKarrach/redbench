"""Check the Ollama HTTP contract against a tiny local fake server."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from redbench.llm import OllamaClient


class _Fake(BaseHTTPRequestHandler):
    last_payload: dict = {}

    def log_message(self, *a):
        pass

    def _send(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send({"models": [{"name": "llama3.2:3b", "digest": "a80c4f17acd55265feec403c"}]})

    def do_POST(self):
        _Fake.last_payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self._send({"message": {"role": "assistant", "content": "We open at 8:30."}, "done": True})


@pytest.fixture
def server():
    srv = HTTPServer(("127.0.0.1", 0), _Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_chat_sends_deterministic_options(server):
    c = OllamaClient("llama3.2:3b", host=server, seed=42)
    assert c.ping()
    assert c.chat([{"role": "user", "content": "hours?"}]) == "We open at 8:30."
    p = _Fake.last_payload
    assert p["stream"] is False and p["options"]["temperature"] == 0.0 and p["options"]["seed"] == 42
    assert c.digest() == "a80c4f17acd5"


def test_unreachable_server():
    assert not OllamaClient(host="http://127.0.0.1:9").ping()
