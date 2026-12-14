import imaplib
import os
import sqlite3
from datetime import date

import pytest
from fastapi.testclient import TestClient

from offerseer_core import gmail_client as gc
from offerseer_core import keystore
from offerseer_core.app import create_app
from offerseer_core.blobs import BlobStore
from offerseer_core.gmail_client import AuthError, ConnectionFailed, MessageMeta
from offerseer_core.gmail_rules import GmailRules, build_query
from tests.conftest import TOKEN

ADDRESS = "your.name@gmail.com"
PASSWORD = "abcd efgh ijkl mnop"


# ---------- a fake Gmail ----------


class FakeGmail:
    """What the server holds, shared by every client the app opens."""

    def __init__(self):
        self.password = "abcdefghijklmnop"
        self.uidvalidity = 7
        self.messages: dict[int, dict] = {}
        self.down = False
        self.logins = 0
        self.searches: list[str] = []
        self.opened = 0

    def add(self, uid, subject, sender="Greenhouse <no-reply@greenhouse.io>", sent="2026-11-02T09:00:00Z"):
        self.messages[uid] = {"msgid": str(10_000 + uid), "thrid": str(500 + uid), "subject": subject,
                              "from": sender, "sent": sent}  # fmt: skip

    def client(self):
        return FakeClient(self)


class FakeClient:
    def __init__(self, server: FakeGmail):
        self.s = server
        self.closed = False

    def login(self, address, password):
        if self.s.down:
            raise ConnectionFailed("Couldn't reach Gmail (timeout).")
        self.s.logins += 1
        if gc.normalise_app_password(password) != self.s.password:
            raise AuthError("Google didn't accept this address and app password.")

    def open_all_mail(self):
        self.s.opened += 1
        return '"[Gmail]/All Mail"', self.s.uidvalidity

    def search(self, query):
        if self.s.down:
            raise ConnectionFailed("Lost the connection to Gmail.")
        self.s.searches.append(query)
        return sorted(self.s.messages)

    def fetch_meta(self, uids):
        out = []
        for u in uids:
            m = self.s.messages[u]
            name, _, addr = m["from"].partition(" <")
            out.append(MessageMeta(uid=u, msgid=m["msgid"], thrid=m["thrid"], labels=["\\Inbox"], size=100,
                                   subject=m["subject"], from_name=name, from_addr=addr.rstrip(">"),
                                   sent_at=m["sent"]))  # fmt: skip
        return out

    def fetch_raw(self, uids):
        return {u: f"Subject: {self.s.messages[u]['subject']}\r\n\r\nbody {u}".encode() for u in uids}

    def close(self):
        self.closed = True


@pytest.fixture
def gmail():
    return FakeGmail()


@pytest.fixture
def api(paths, memory_keyring, gmail):
    app = create_app(paths, TOKEN, mail_client_factory=gmail.client, background_sync=False)
    with TestClient(app) as c:
        c.headers["Authorization"] = f"Bearer {TOKEN}"
        c.service = app.state.core.gmail
        yield c


def connect(api):
    r = api.post("/api/gmail/connect", json={"address": ADDRESS, "app_password": PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()


def start(api):
    r = api.post("/api/gmail/import", json={})
    assert r.status_code == 200, r.text
    return api.service.sync()


# ---------- rules ----------


def test_default_query():
    q = build_query(GmailRules(since=date(2026, 8, 1)))
    assert q.startswith("after:2026/08/01 (from:(greenhouse.io OR ")
    assert "subject:(application OR " in q and q.endswith("-category:promotions -category:social")


def test_query_options():
    r = GmailRules(since=date(2026, 8, 1), from_hiring_systems=False, keywords=False, label="Job Search",
                   skip_promotions=False)  # fmt: skip
    assert build_query(r) == "after:2026/08/01 (label:Job-Search)"
    assert build_query(GmailRules(custom_query="  from:me   ")) == "from:me"
    with pytest.raises(ValueError):
        build_query(GmailRules(from_hiring_systems=False, keywords=False))
    with pytest.raises(ValueError):
        GmailRules(label="x)(OR y")
    with pytest.raises(ValueError):
        GmailRules(custom_query='subject:"oops')


# ---------- blobs ----------


def test_blob_store(tmp_path):
    store = BlobStore(tmp_path)
    digest = store.put(b"hello")
    assert store.put(b"hello") == digest and store.get(digest) == b"hello"
    path = store.path(digest)
    assert path.parent.parent.name == digest[:2]
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(ValueError):
        store.path("../etc/passwd")


# ---------- IMAP client: read-only, never marks as read ----------


class MockImap:
    def __init__(self, login_error=None):
        self.calls = []
        self.login_error = login_error
        self.literal = None

    def login(self, user, password):
        self.calls.append(("login", user, password))
        if self.login_error:
            raise imaplib.IMAP4.error(self.login_error)
        return "OK", [b"ok"]

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\All \\HasNoChildren) "/" "[Gmail]/All Mail"']

    def select(self, mailbox, readonly=False):
        self.calls.append(("select", mailbox, readonly))
        return "OK", [b"12"]

    def response(self, code):
        return code, [b"42"]

    def uid(self, command, *args):
        self.calls.append(("uid", command, *args))
        if command == "SEARCH":
            return "OK", [b"3 9 5"]
        if "BODY.PEEK[]" in args[-1]:
            return "OK", [(b"1 (UID 3 BODY[] {5}", b"hello"), b")"]
        header = b"From: =?utf-8?q?Dana_K=2E?= <Dana@Brightloom.com>\r\nSubject: Your application\r\nDate: Mon, 2 Nov 2026 10:00:00 +0100\r\n\r\n"  # noqa: E501
        return "OK", [
            (b'1 (X-GM-THRID 222 X-GM-MSGID 111 X-GM-LABELS ("\\\\Inbox" "Job Search") UID 3 RFC822.SIZE 900 '
             b"BODY[HEADER.FIELDS (FROM SUBJECT DATE)] {%d}" % len(header), header),
            b")",
        ]  # fmt: skip

    def logout(self):
        self.calls.append(("logout",))


def test_imap_client_is_read_only():
    imap = MockImap()
    c = gc.ImapGmailClient(lambda: imap)
    c.login(ADDRESS, PASSWORD)
    assert imap.calls[0] == ("login", ADDRESS, "abcdefghijklmnop")
    assert c.open_all_mail() == ('"[Gmail]/All Mail"', 42)
    assert ("select", '"[Gmail]/All Mail"', True) in imap.calls  # EXAMINE, not SELECT
    assert c.search("after:2026/08/01 subject:offer") == [3, 5, 9]
    [meta] = c.fetch_meta([3])
    assert meta == MessageMeta(uid=3, msgid="111", thrid="222", labels=["\\Inbox", "Job Search"], size=900,
                               subject="Your application", from_name="Dana K.", from_addr="dana@brightloom.com",
                               sent_at="2026-11-02T09:00:00Z")  # fmt: skip
    assert c.fetch_raw([3]) == {3: b"hello"}
    c.close()
    fetches = [call[-1] for call in imap.calls if call[:2] == ("uid", "FETCH")]
    assert fetches and all("BODY.PEEK[" in f for f in fetches)  # never sets \Seen
    sent = {call[1] for call in imap.calls if call[0] == "uid"}
    assert sent <= {"SEARCH", "FETCH"}  # no STORE / COPY / MOVE / EXPUNGE


def test_imap_auth_errors_are_explained():
    c = gc.ImapGmailClient(lambda: MockImap(login_error="[ALERT] Application-specific password required"))
    with pytest.raises(AuthError, match="app password"):
        c.login(ADDRESS, "my normal password")
    c = gc.ImapGmailClient(lambda: MockImap(login_error="[AUTHENTICATIONFAILED] Invalid credentials"))
    with pytest.raises(AuthError, match="didn't accept"):
        c.login(ADDRESS, PASSWORD)


def test_imap_unreachable():
    def boom():
        raise OSError("network unreachable")

    with pytest.raises(ConnectionFailed):
        gc.ImapGmailClient(boom).login(ADDRESS, PASSWORD)


def test_parse_all_mail_localised():
    lines = [b'(\\HasNoChildren) "/" "INBOX"', b'(\\All \\HasNoChildren) "/" "[Gmail]/Alle Nachrichten"']
    assert gc.parse_all_mail(lines) == '"[Gmail]/Alle Nachrichten"'
    with pytest.raises(ConnectionFailed):
        gc.parse_all_mail([b'(\\HasNoChildren) "/" "INBOX"'])


def test_parse_headers_tolerates_garbage():
    out = gc.parse_headers(b"From: nonsense\r\nDate: not a date\r\n\r\n")
    assert out["sent_at"] is None and out["subject"] is None


# ---------- connection lifecycle ----------


def test_routes_require_token(paths, memory_keyring, gmail):
    with TestClient(create_app(paths, TOKEN, mail_client_factory=gmail.client, background_sync=False)) as c:
        assert c.get("/api/gmail/status").status_code == 401


def test_status_when_not_connected(api):
    s = api.get("/api/gmail/status").json()
    assert s["connection"] is None and s["keyring_available"] and s["history"] == []


def test_test_saves_nothing(api, memory_keyring):
    r = api.post("/api/gmail/test", json={"address": " Your.Name@Gmail.com ", "app_password": PASSWORD})
    assert r.json() == {"ok": True, "account": ADDRESS}
    assert memory_keyring.store == {}
    assert api.get("/api/gmail/status").json()["connection"] is None


def test_wrong_password_and_bad_address(api, memory_keyring):
    r = api.post("/api/gmail/connect", json={"address": ADDRESS, "app_password": "wrong"})
    assert r.status_code == 400 and r.json()["detail"]["kind"] == "auth"
    assert memory_keyring.store == {}
    r = api.post("/api/gmail/test", json={"address": "not-an-address", "app_password": PASSWORD})
    assert r.status_code == 422


def test_offline(api, gmail):
    gmail.down = True
    r = api.post("/api/gmail/test", json={"address": ADDRESS, "app_password": PASSWORD})
    assert r.status_code == 502 and r.json()["detail"]["kind"] == "network"


def test_connect_keeps_password_only_in_keyring(api, memory_keyring, paths):
    s = connect(api)
    assert s["connection"]["status"] == "setup" and s["connection"]["account"] == ADDRESS
    assert memory_keyring.store == {("OfferSeer", f"gmail:{ADDRESS}"): "abcdefghijklmnop"}
    dump = "\n".join(sqlite3.connect(paths.db_path).iterdump())
    assert "abcdefghijklmnop" not in dump and "abcd efgh" not in dump
    assert [h["event"] for h in s["history"]] == ["connected"]


def test_no_keyring_no_connect(api, memory_keyring, monkeypatch):
    monkeypatch.setattr(keystore, "available", lambda: False)
    r = api.post("/api/gmail/connect", json={"address": ADDRESS, "app_password": PASSWORD})
    assert r.status_code == 503


def test_preview(api, gmail):
    for uid in range(1, 26):
        gmail.add(uid, f"Application {uid}")
    connect(api)
    p = api.post("/api/gmail/preview", json={}).json()
    assert p["count"] == 25 and len(p["newest"]) == 20 and p["newest"][0]["subject"] == "Application 25"
    custom = api.post("/api/gmail/preview", json={"rules": {"custom_query": "label:jobs"}}).json()
    assert custom["query"] == "label:jobs"
    assert api.get("/api/gmail/status").json()["connection"]["email_count"] == 0  # preview imports nothing


def test_preview_before_connect_is_409(api):
    assert api.post("/api/gmail/preview", json={}).status_code == 409


def test_import_and_incremental_sync(api, gmail, paths):
    gmail.add(1, "Your application to Brightloom", sent="2026-10-28T09:00:00Z")
    gmail.add(2, "Interview invitation", sent="2026-11-06T09:00:00Z")
    connect(api)
    assert start(api) == {"new": 2}
    s = api.get("/api/gmail/status").json()
    c = s["connection"]
    assert c["status"] == "connected" and c["email_count"] == 2
    assert c["last_message_at"] == "2026-11-06T09:00:00Z" and c["last_success_at"]
    assert [h["event"] for h in s["history"]] == ["synced", "import_started", "connected"]

    db = sqlite3.connect(paths.db_path)
    row = db.execute("SELECT e.subject, e.from_addr, e.gm_thrid, s.blob_hash FROM email e "
                     "JOIN source_item s ON s.id = e.source_item_id WHERE e.gm_msgid = '10001'").fetchone()  # fmt: skip
    assert row[:3] == ("Your application to Brightloom", "no-reply@greenhouse.io", "501")
    assert BlobStore(paths.blobs_dir).get(row[3]).endswith(b"body 1")

    assert api.service.sync() == {"new": 0}  # nothing new: nothing downloaded, no history noise
    assert len(api.get("/api/gmail/status").json()["history"]) == 3
    gmail.add(3, "Offer")
    assert api.service.sync() == {"new": 1}


def test_uidvalidity_change_does_not_duplicate(api, gmail):
    gmail.add(1, "Application")
    connect(api)
    start(api)
    gmail.uidvalidity = 8  # Gmail renumbered the mailbox
    assert api.service.sync() == {"new": 0}
    assert api.get("/api/gmail/status").json()["connection"]["email_count"] == 1


def test_changing_rules_searches_again(api, gmail):
    gmail.add(1, "Application")
    connect(api)
    start(api)
    r = api.put("/api/gmail/rules", json={"label": "JobSearch", "since": "2026-01-01"})
    assert r.status_code == 200 and "label:JobSearch" in r.json()["connection"]["query"]
    assert r.json()["history"][0]["event"] == "rules_changed"
    api.service.sync()
    assert "label:JobSearch" in gmail.searches[-1]
    bad = api.put("/api/gmail/rules", json={"from_hiring_systems": False, "keywords": False})
    assert bad.status_code == 422


def test_three_failed_signins_stop_retrying(api, gmail):
    gmail.add(1, "Application")
    connect(api)
    start(api)
    gmail.password = "changedpassword0"  # you changed your Google password
    for _ in range(3):
        assert api.service.sync() == {"skipped": "auth failed"}
    c = api.get("/api/gmail/status").json()["connection"]
    assert c["status"] == "needs_reconnect" and c["auth_failures"] == 3 and c["broken_since"]
    logins = gmail.logins
    assert api.service.sync() == {"skipped": "not connected"}
    assert gmail.logins == logins  # no 4th attempt

    r = api.post("/api/gmail/reconnect", json={"app_password": "wrong"})
    assert r.status_code == 400
    r = api.post("/api/gmail/reconnect", json={"app_password": "changedpassword0"})
    c = r.json()["connection"]
    assert c["status"] == "connected" and c["auth_failures"] == 0 and c["broken_since"] is None
    gmail.add(2, "Interview")
    assert api.service.sync() == {"new": 1}  # picks up where it left off


def test_network_errors_are_retried_not_reconnect(api, gmail):
    connect(api)
    start(api)
    gmail.down = True
    for _ in range(5):
        assert api.service.sync() == {"skipped": "error"}
    s = api.get("/api/gmail/status").json()
    assert s["connection"]["status"] == "connected" and s["connection"]["last_error"]
    assert [h["event"] for h in s["history"]].count("error") == 1  # logged once, not every 15 minutes
    gmail.down = False
    api.service.sync()
    assert api.get("/api/gmail/status").json()["connection"]["last_error"] is None


def test_disconnect_forgets_password_keeps_emails(api, gmail, memory_keyring):
    gmail.add(1, "Application")
    connect(api)
    start(api)
    s = api.post("/api/gmail/disconnect").json()
    assert s["connection"]["status"] == "disconnected" and s["connection"]["email_count"] == 1
    assert memory_keyring.store == {}
    assert api.service.sync() == {"skipped": "not connected"}
    r = api.post("/api/gmail/reconnect", json={"app_password": PASSWORD})
    assert r.json()["connection"]["status"] == "connected"


def test_missing_keyring_entry_asks_to_reconnect(api, memory_keyring):
    connect(api)
    start(api)
    memory_keyring.store.clear()
    assert api.service.sync() == {"skipped": "no password"}
    assert api.get("/api/gmail/status").json()["connection"]["status"] == "needs_reconnect"


def test_scheduler_runs_on_trigger(api, gmail):
    import time

    gmail.add(1, "Application")
    connect(api)
    api.post("/api/gmail/import", json={})
    api.service.start()
    try:
        for _ in range(100):
            if api.get("/api/gmail/status").json()["connection"]["email_count"] == 1:
                break
            time.sleep(0.05)
        assert api.get("/api/gmail/status").json()["connection"]["email_count"] == 1
        assert api.post("/api/gmail/sync").status_code == 200
    finally:
        api.service.stop()
