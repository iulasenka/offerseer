"""Read-only Gmail access over IMAP with an app password.

Safety, enforced here and tested:
- The mailbox is opened with EXAMINE (read-only), never SELECT.
- Messages are fetched with BODY.PEEK, which never sets the \\Seen flag: nothing is marked as read.
- No command that changes the mailbox (STORE, COPY, MOVE, EXPUNGE, APPEND) exists in this module.
- TLS with certificate verification; the password is never logged.

Uses Gmail's IMAP extensions: X-GM-RAW (Gmail search on the server, so only matching mail is
downloaded), X-GM-MSGID (stable message id), X-GM-THRID (thread id), X-GM-LABELS.
"""

from __future__ import annotations

import email.policy
import imaplib
import re
import ssl
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC
from email.parser import BytesHeaderParser
from email.utils import getaddresses, parsedate_to_datetime
from typing import Protocol

GMAIL_HOST = "imap.gmail.com"
GMAIL_PORT = 993
TIMEOUT_S = 30
META_BATCH = 200
RAW_BATCH = 25


class AuthError(Exception):
    """Google refused the address or app password. The message is written for you, not for logs."""


class ConnectionFailed(Exception):
    """Couldn't reach Gmail (offline, timeout, TLS problem) or the connection dropped."""


@dataclass
class MessageMeta:
    uid: int
    msgid: str
    thrid: str | None = None
    labels: list[str] = field(default_factory=list)
    size: int | None = None
    subject: str | None = None
    from_name: str | None = None
    from_addr: str | None = None
    sent_at: str | None = None  # ISO-8601 UTC


class MailClient(Protocol):
    def login(self, address: str, password: str) -> None: ...
    def open_all_mail(self) -> tuple[str, int]: ...  # (mailbox name, UIDVALIDITY)
    def search(self, query: str) -> list[int]: ...
    def fetch_meta(self, uids: list[int]) -> list[MessageMeta]: ...
    def fetch_raw(self, uids: list[int]) -> dict[int, bytes]: ...
    def close(self) -> None: ...


def normalise_app_password(password: str) -> str:
    """Google shows app passwords as 'abcd efgh ijkl mnop'; IMAP wants the 16 letters."""
    return "".join(password.split())


def friendly_auth_error(raw: str) -> str:
    text = raw.lower()
    if "application-specific password required" in text:
        return "Google needs an app password here, not your normal Google password."
    if "web login required" in text or "log in via your web browser" in text:
        return "Google wants you to sign in to Gmail in your browser once, then try again."
    return (
        "Google didn't accept this address and app password. Check both, or create a new app password "
        "(it changes if you change your Google password)."
    )


def _imap_quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _batches(items: list[int], size: int) -> Iterable[list[int]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


_LIST_LINE = re.compile(rb'^\((?P<flags>[^)]*)\) (?P<delim>"[^"]*"|NIL) (?P<name>.+)$')


def parse_all_mail(list_lines: list[bytes]) -> str:
    """Find the folder flagged \\All (its name depends on your Gmail language)."""
    for line in list_lines:
        if not isinstance(line, bytes):
            continue
        m = _LIST_LINE.match(line)
        if m and b"\\All" in m.group("flags").split():
            name = m.group("name").decode("utf-8", "replace")
            return name if name.startswith('"') else _imap_quote(name)
    raise ConnectionFailed("Couldn't find Gmail's All Mail folder.")


def _tokens(s: str) -> list[str]:
    """Split an IMAP list body into atoms and quoted strings."""
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c.isspace():
            i += 1
        elif c == '"':
            j, buf = i + 1, []
            while j < len(s) and s[j] != '"':
                if s[j] == "\\" and j + 1 < len(s):
                    j += 1
                buf.append(s[j])
                j += 1
            out.append("".join(buf))
            i = j + 1
        else:
            j = i
            while j < len(s) and not s[j].isspace():
                j += 1
            out.append(s[i:j])
            i = j
    return out


def _labels(meta: str) -> list[str]:
    start = meta.find("X-GM-LABELS (")
    if start < 0:
        return []
    i, depth, buf, in_quote = start + len("X-GM-LABELS ("), 1, [], False
    while i < len(meta):
        c = meta[i]
        if c == '"' and meta[i - 1] != "\\":
            in_quote = not in_quote
        elif not in_quote and c == "(":
            depth += 1
        elif not in_quote and c == ")":
            depth -= 1
            if depth == 0:
                break
        buf.append(c)
        i += 1
    return _tokens("".join(buf))


def _num(meta: str, name: str) -> int | None:
    m = re.search(rf"\b{re.escape(name)} (\d+)", meta)
    return int(m.group(1)) if m else None


def _safe(fn: Callable[[], object]) -> object:
    """A malformed header shouldn't stop the import: keep going without it."""
    try:
        return fn()
    except Exception:  # noqa: BLE001
        return None


def _from(value: object) -> tuple[str | None, str | None]:
    if value is None:
        return None, None
    name, addr = getaddresses([str(value)])[0]
    return (name or None), (addr.lower() or None)


def _date(value: object) -> str | None:
    if value is None:
        return None
    dt = parsedate_to_datetime(str(value))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_headers(raw: bytes) -> dict:
    msg = BytesHeaderParser(policy=email.policy.default).parsebytes(raw)
    subject = _safe(lambda: str(msg["Subject"]) if msg["Subject"] is not None else None)
    sender = _safe(lambda: _from(msg["From"])) or (None, None)
    sent_at = _safe(lambda: _date(msg["Date"]))
    return {"subject": subject, "from_name": sender[0], "from_addr": sender[1], "sent_at": sent_at}


def parse_fetch(data: list) -> list[tuple[str, bytes]]:
    """imaplib FETCH data -> [(attributes text, literal bytes)].

    Attributes can come before the literal (in the tuple) or after it (in the next bytes item).
    """
    records: list[tuple[str, bytes]] = []
    for item in data:
        if isinstance(item, tuple) and len(item) == 2:
            records.append((item[0].decode("utf-8", "replace"), item[1]))
        elif isinstance(item, bytes) and records and item.strip() not in (b"", b")"):
            meta, body = records[-1]
            records[-1] = (meta + " " + item.decode("utf-8", "replace"), body)
    return records


class ImapGmailClient:
    def __init__(self, imap_factory: Callable[..., imaplib.IMAP4] | None = None):
        self._factory = imap_factory or (
            lambda: imaplib.IMAP4_SSL(
                GMAIL_HOST, GMAIL_PORT, ssl_context=ssl.create_default_context(), timeout=TIMEOUT_S
            )
        )
        self._imap: imaplib.IMAP4 | None = None

    def _call(self, fn, *args):
        try:
            typ, data = fn(*args)
        except (TimeoutError, imaplib.IMAP4.abort, OSError, ssl.SSLError) as e:
            raise ConnectionFailed(f"Lost the connection to Gmail ({type(e).__name__}).") from e
        except imaplib.IMAP4.error as e:
            raise ConnectionFailed(f"Gmail refused a request: {e}") from e
        if typ != "OK":
            raise ConnectionFailed(f"Gmail answered {typ}: {data!r:.200}")
        return data

    def login(self, address: str, password: str) -> None:
        try:
            self._imap = self._factory()
        except (TimeoutError, OSError, ssl.SSLError) as e:
            raise ConnectionFailed(f"Couldn't reach Gmail ({type(e).__name__}). Check your internet connection.") from e
        try:
            self._imap.login(address, normalise_app_password(password))
        except imaplib.IMAP4.abort as e:
            raise ConnectionFailed("The connection to Gmail dropped while signing in.") from e
        except imaplib.IMAP4.error as e:
            raise AuthError(friendly_auth_error(str(e))) from e
        except (TimeoutError, OSError) as e:
            raise ConnectionFailed(f"Couldn't reach Gmail ({type(e).__name__}).") from e

    def open_all_mail(self) -> tuple[str, int]:
        assert self._imap is not None
        mailbox = parse_all_mail(self._call(self._imap.list))
        # readonly=True makes imaplib send EXAMINE instead of SELECT: the mailbox can't change.
        self._call(self._imap.select, mailbox, True)
        _, values = self._imap.response("UIDVALIDITY")
        uidvalidity = int(values[0]) if values and values[0] else 0
        return mailbox, uidvalidity

    def search(self, query: str) -> list[int]:
        assert self._imap is not None
        if query.isascii():
            data = self._call(self._imap.uid, "SEARCH", "X-GM-RAW", _imap_quote(query))
        else:
            self._imap.literal = query.encode("utf-8")
            data = self._call(self._imap.uid, "SEARCH", "CHARSET", "UTF-8", "X-GM-RAW")
        return sorted(int(x) for x in (data[0] or b"").split())

    def fetch_meta(self, uids: list[int]) -> list[MessageMeta]:
        assert self._imap is not None
        out = []
        for batch in _batches(uids, META_BATCH):
            data = self._call(
                self._imap.uid, "FETCH", ",".join(map(str, batch)),
                "(UID RFC822.SIZE X-GM-MSGID X-GM-THRID X-GM-LABELS BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])",
            )  # fmt: skip
            for meta, header in parse_fetch(data):
                uid, msgid = _num(meta, "UID"), _num(meta, "X-GM-MSGID")
                if uid is None or msgid is None:
                    continue
                thrid = _num(meta, "X-GM-THRID")
                out.append(
                    MessageMeta(uid=uid, msgid=str(msgid), thrid=str(thrid) if thrid else None, labels=_labels(meta),
                                size=_num(meta, "RFC822.SIZE"), **parse_headers(header))
                )  # fmt: skip
        return out

    def fetch_raw(self, uids: list[int]) -> dict[int, bytes]:
        assert self._imap is not None
        out: dict[int, bytes] = {}
        for batch in _batches(uids, RAW_BATCH):
            data = self._call(self._imap.uid, "FETCH", ",".join(map(str, batch)), "(UID BODY.PEEK[])")
            for meta, raw in parse_fetch(data):
                uid = _num(meta, "UID")
                if uid is not None:
                    out[uid] = raw
        return out

    def close(self) -> None:
        if self._imap is None:
            return
        try:
            self._imap.logout()
        except Exception:  # noqa: BLE001, S110 - best effort
            pass
        self._imap = None
