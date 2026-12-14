"""Turn an original email (.eml bytes) into readable text for classification and the review queue.

Prefers the text/plain part; otherwise converts HTML to text (scripts, styles and images dropped).
Quoted earlier messages ("On … wrote:", "> …", forwarded headers) are cut off, so a reply is judged
by what's new in it.
"""

from __future__ import annotations

import email
import email.policy
import re
from dataclasses import dataclass
from email.message import EmailMessage
from html.parser import HTMLParser

MAX_TEXT = 20_000

_QUOTE_STARTS = [
    re.compile(r"^\s*On .{1,200}wrote:\s*$", re.I),
    re.compile(r"^\s*Am .{1,200}schrieb .{1,100}:\s*$", re.I),
    re.compile(r"^\s*Le .{1,200}a écrit\s*:\s*$", re.I),
    re.compile(r"^\s*-{2,}\s*Original Message\s*-{2,}\s*$", re.I),
    re.compile(r"^\s*-{2,}\s*Forwarded message\s*-{2,}\s*$", re.I),
    re.compile(r"^\s*From:\s.+$", re.I),  # Outlook-style quoted header block (only after some text)
    re.compile(r"^_{10,}\s*$"),
]


@dataclass
class ParsedEmail:
    text: str
    has_calendar: bool  # contains a calendar invitation (text/calendar part)
    bulk: bool  # has List-Unsubscribe / Precedence: bulk (newsletters, job alerts)
    reply_to: str | None
    in_reply_to: str | None


class _HtmlText(HTMLParser):
    _SKIP = {"script", "style", "head", "title", "noscript"}
    _BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "blockquote"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        self.quote = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP:
            self.skip += 1
        elif tag == "blockquote" or (tag == "div" and ("class", "gmail_quote") in attrs):
            self.quote += 1
        if tag in self._BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self._SKIP and self.skip:
            self.skip -= 1
        elif tag == "blockquote" and self.quote:
            self.quote -= 1
        if tag in self._BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip and not self.quote:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    p = _HtmlText()
    try:
        p.feed(html)
        p.close()
    except Exception:  # noqa: BLE001, S110 - malformed HTML: keep what we have
        pass
    return "".join(p.parts)


def strip_quoted(text: str) -> str:
    lines = text.splitlines()
    out: list[str] = []
    for line in lines:
        if line.lstrip().startswith(">"):
            continue
        if any(p.match(line) for p in _QUOTE_STARTS) and any(x.strip() for x in out):
            break
        out.append(line)
    return "\n".join(out)


def tidy(text: str) -> str:
    text = text.replace("\r", "").replace("\xa0", " ").replace("​", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:MAX_TEXT]


def _part_text(part: EmailMessage) -> str:
    try:
        return part.get_content()
    except Exception:  # noqa: BLE001 - unknown charset: decode leniently
        payload = part.get_payload(decode=True) or b""
        return payload.decode("utf-8", "replace")


def parse(raw: bytes) -> ParsedEmail:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    assert isinstance(msg, EmailMessage)
    plain = html = None
    has_calendar = False
    for part in msg.walk():
        if part.is_multipart() or part.get_content_disposition() == "attachment":
            if part.get_content_type() == "text/calendar":
                has_calendar = True
            continue
        ctype = part.get_content_type()
        if ctype == "text/plain" and plain is None:
            plain = _part_text(part)
        elif ctype == "text/html" and html is None:
            html = _part_text(part)
        elif ctype == "text/calendar":
            has_calendar = True
    text = plain if plain and plain.strip() else html_to_text(html or "")
    bulk = bool(msg.get("List-Unsubscribe")) or str(msg.get("Precedence", "")).lower() in ("bulk", "list")
    return ParsedEmail(
        text=tidy(strip_quoted(text)),
        has_calendar=has_calendar,
        bulk=bulk,
        reply_to=str(msg.get("Reply-To")) if msg.get("Reply-To") else None,
        in_reply_to=str(msg.get("In-Reply-To")) if msg.get("In-Reply-To") else None,
    )
