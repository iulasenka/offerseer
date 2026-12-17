"""The real Ollama client, against a stand-in server on this computer."""

import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from offerseer_core import llm

ANSWER = {
    "label": "offer",
    "confidence": 0.85,
    "company": "Brightloom",
    "role_title": "Analyst",
    "reason": "offers the job",
}


class StubOllama(ThreadingHTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), StubHandler)
        self.replies: dict[str, tuple[int, bytes]] = {}
        self.requests: list[tuple[str, str, dict | None]] = []

    def reply(self, path: str, body: dict | bytes, status: int = 200):
        self.replies[path] = (status, body if isinstance(body, bytes) else json.dumps(body).encode())


class StubHandler(BaseHTTPRequestHandler):
    server: StubOllama

    def _serve(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length)) if length else None
        self.server.requests.append((self.command, self.path, body))
        status, data = self.server.replies.get(self.path, (404, b"{}"))
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = _serve

    def log_message(self, *args):
        pass


def serve():
    stub = StubOllama()
    thread = threading.Thread(target=stub.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    yield stub
    stub.shutdown()
    stub.server_close()
    thread.join()


@pytest.fixture
def server():
    yield from serve()


@pytest.fixture
def proxy():
    yield from serve()


@pytest.fixture
def ollama(server):
    return llm.Ollama(llm.LocalAISettings(url=f"http://127.0.0.1:{server.server_port}"), timeout=5)


def test_classify_returns_the_models_answer(server, ollama):
    server.reply("/api/chat", {"message": {"content": json.dumps(ANSWER)}})
    c = ollama.classify("Good news", "Dana <dana@brightloom.com>", "We'd like you to join us.")
    assert (c.label, c.confidence, c.method) == ("offer", 0.85, "llm")
    assert (c.company, c.role_title) == ("Brightloom", "Analyst")
    assert "offers the job" in c.reason


def test_classify_sends_a_constrained_request(server, ollama):
    server.reply("/api/chat", {"message": {"content": json.dumps(ANSWER)}})
    ollama.classify("Good news", "Dana <dana@brightloom.com>", "x" * llm.MAX_EMAIL_CHARS + "CUT")
    [(method, path, body)] = server.requests
    assert (method, path) == ("POST", "/api/chat")
    assert (body["model"], body["stream"]) == (llm.DEFAULT_MODEL, False)
    assert body["format"] == llm.SCHEMA and body["options"] == {"temperature": 0}
    system, user = body["messages"]
    assert system == {"role": "system", "content": llm.SYSTEM}
    assert user == {
        "role": "user",
        "content": "From: Dana <dana@brightloom.com>\nSubject: Good news\n\n" + "x" * llm.MAX_EMAIL_CHARS,
    }


@pytest.mark.parametrize("reply", [{}, {"message": {}}, {"message": {"content": "not json"}}])
def test_classify_unreadable_answer_is_not_sure(server, ollama, reply):
    server.reply("/api/chat", reply)
    c = ollama.classify(None, "a@b.example", "Hello")
    assert (c.label, c.confidence) == ("other", 0.0)


@pytest.mark.parametrize("status,body", [(500, b"{}"), (404, b"{}"), (200, b"<html>")])
def test_classify_failed_request_is_unavailable(server, ollama, status, body):
    server.reply("/api/chat", body, status)
    with pytest.raises(llm.LocalAIUnavailable):
        ollama.classify(None, "a@b.example", "Hello")


@pytest.mark.parametrize(
    "model,installed,available",
    [
        (llm.DEFAULT_MODEL, [llm.DEFAULT_MODEL], True),
        ("llama3.1", ["llama3.1:latest"], True),
        (llm.DEFAULT_MODEL, ["llama3.1:70b"], False),
        (llm.DEFAULT_MODEL, [], False),
    ],
)
def test_check_looks_for_the_model(server, ollama, model, installed, available):
    ollama.settings.model = model
    server.reply("/api/tags", {"models": [{"name": name} for name in installed]})
    result = ollama.check()
    assert result["available"] is result["model_installed"] is available
    assert result["models"] == installed
    assert (result["error"] is None) if available else (f"ollama pull {model}" in result["error"])


def test_check_reports_ollama_unreachable(server, ollama):
    server.reply("/api/tags", {}, 503)
    result = ollama.check()
    assert (result["available"], result["models"]) == (False, [])
    assert "isn't running" in result["error"]


@pytest.fixture(params=["http_proxy", "HTTP_PROXY", "system"])
def proxy_configured(request, proxy, monkeypatch):
    for name in ("http_proxy", "HTTP_PROXY", "no_proxy", "NO_PROXY", "REQUEST_METHOD"):
        monkeypatch.delenv(name, raising=False)
    url = f"http://127.0.0.1:{proxy.server_port}"
    if request.param == "system":  # where urllib reads the Windows and macOS proxy settings
        monkeypatch.setattr(urllib.request, "getproxies", lambda: {"http": url})
        monkeypatch.setattr(urllib.request, "proxy_bypass", lambda host: False)
    else:
        monkeypatch.setenv(request.param, url)
    monkeypatch.setattr(urllib.request, "_opener", None)  # urlopen caches the proxies it first saw
    return proxy


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_email_text_never_goes_through_a_proxy(server, ollama, proxy_configured, host):
    ollama.settings.url = f"http://{host}:{server.server_port}"
    server.reply("/api/chat", {"message": {"content": json.dumps(ANSWER)}})
    server.reply("/api/tags", {"models": [{"name": llm.DEFAULT_MODEL}]})
    try:
        ollama.classify("Good news", "Dana <dana@brightloom.com>", "private email text")
        ollama.check()
    finally:
        assert proxy_configured.requests == []
    assert [path for _, path, _ in server.requests] == ["/api/chat", "/api/tags"]


def test_no_fallback_to_a_proxy_when_ollama_is_down(proxy_configured):
    ollama = llm.Ollama(llm.LocalAISettings(url="http://127.0.0.1:1"), timeout=2)
    try:
        with pytest.raises(llm.LocalAIUnavailable):
            ollama.classify("Good news", "Dana <dana@brightloom.com>", "private email text")
    finally:
        assert proxy_configured.requests == []
