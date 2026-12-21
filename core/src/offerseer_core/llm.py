"""Local AI through Ollama (DESIGN.md 3.3, tier 2). Runs only on this computer.

- Talks only to Ollama on localhost (refuses any other host), so email text never leaves the device.
- Output is constrained to a JSON schema; anything that doesn't parse is treated as "not sure".
- Used only on the compute device, for emails the rules don't recognise.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator

from .classify import LABEL_TEXT, LABELS, Classification

DEFAULT_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "llama3.1:8b"
SETTINGS_KEY = "local_ai"
MAX_EMAIL_CHARS = 6000
# Not urlopen(): it obeys http_proxy and the system proxy, which would send email text to the proxy.
_NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class LocalAISettings(BaseModel):
    enabled: bool = True
    model: str = Field(default=DEFAULT_MODEL, min_length=1, max_length=100, pattern=r"^[\w.:/-]+$")
    url: str = DEFAULT_URL

    @field_validator("url")
    @classmethod
    def _loopback(cls, v: str) -> str:
        u = urlparse(v)
        if u.scheme != "http" or u.hostname not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("local AI must run on this computer (http://127.0.0.1:<port>)")
        return v.rstrip("/")


class LocalAIUnavailable(Exception):
    pass


SCHEMA = {
    "type": "object",
    "properties": {
        "label": {"type": "string", "enum": list(LABELS)},
        "confidence": {"type": "number"},
        "company": {"type": ["string", "null"]},
        "role_title": {"type": ["string", "null"]},
        "reason": {"type": "string"},
    },
    "required": ["label", "confidence", "company", "role_title", "reason"],
}

SYSTEM = (
    "You sort emails from a person's job search. Reply with JSON only.\n"
    "label is one of:\n"
    + "\n".join(f"- {k}: {v}" for k, v in LABEL_TEXT.items())
    + "\n- interview_invite means they ask to arrange a new interview or call; scheduling means a time is being"
    " confirmed, moved or sent as a calendar invite.\n"
    "- follow_up: a reminder, a check-in, or a request for information or documents (forms, references, right to"
    " work, assessments to complete, salary expectations) that doesn't change where the application stands.\n"
    "- other: anything not about one of the person's own applications (job alerts, newsletters, ads).\n"
    "confidence is 0..1: how sure you are about the label.\n"
    "company is the hiring company (not the hiring system such as Greenhouse or Workday, not a job board), or null.\n"
    "role_title is the job title applied for, or null. reason is one short sentence."
)


@dataclass
class Ollama:
    settings: LocalAISettings
    timeout: float = 120.0

    def _request(self, path: str, body: dict | None = None, timeout: float | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(  # noqa: S310 - URL validated to be http on loopback
            self.settings.url + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST" if body is not None else "GET",
        )
        try:
            with _NO_PROXY.open(req, timeout=timeout or self.timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise LocalAIUnavailable(
                "Ollama isn't running on this computer (start it, or turn off local AI in Settings)"
            ) from e

    def models(self) -> list[str]:
        return sorted(m.get("name", "") for m in self._request("/api/tags", timeout=2).get("models", []))

    def check(self) -> dict:
        """{"available": bool, "models": [...], "model_installed": bool, "error": str | None}"""
        try:
            models = self.models()
        except LocalAIUnavailable as e:
            return {"available": False, "models": [], "model_installed": False, "error": str(e)}
        installed = any(m == self.settings.model or m.split(":")[0] == self.settings.model for m in models)
        error = (
            None
            if installed
            else f"model {self.settings.model} isn't installed: run `ollama pull {self.settings.model}`"
        )
        return {"available": installed, "models": models, "model_installed": installed, "error": error}

    def classify(self, subject: str | None, sender: str, body: str) -> Classification:
        prompt = f"From: {sender}\nSubject: {subject or ''}\n\n{body[:MAX_EMAIL_CHARS]}"
        out = self._request(
            "/api/chat",
            {
                "model": self.settings.model,
                "stream": False,
                "format": SCHEMA,
                "options": {"temperature": 0},
                "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
            },
        )
        return parse_answer(out.get("message", {}).get("content", ""))


def parse_answer(content: str) -> Classification:
    try:
        data = json.loads(content)
        label = data["label"]
        if label not in LABELS:
            raise ValueError(label)
        conf = max(0.0, min(1.0, float(data.get("confidence", 0))))
    except (ValueError, KeyError, TypeError):
        return Classification("other", 0.0, "llm", "the local AI's answer couldn't be read")

    def text(key: str) -> str | None:
        v = data.get(key)
        return v.strip()[:200] or None if isinstance(v, str) and v.strip().lower() not in ("null", "none", "") else None

    # Small models are overconfident: cap so that only clear cases skip the review queue.
    conf = min(conf, 0.9)
    reason = text("reason") or "local AI"
    return Classification(
        label,
        conf,
        "llm",
        f"the local AI read it as {LABEL_TEXT[label].lower()}: {reason}",
        company=text("company"),
        role_title=text("role_title"),
    )
