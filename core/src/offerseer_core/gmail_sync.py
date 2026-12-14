"""Gmail connection: set up, import, keep in sync, reconnect, disconnect (DESIGN.md 3.2).

- The app password is kept only in the OS keyring (key "gmail:<address>"), never in the database.
- Only emails matching your import rules are downloaded. Originals go to the blob store; the database
  keeps sender, subject, date, thread and labels.
- Sync is incremental: Gmail's UID numbers are a high-water mark (reset if Gmail's UIDVALIDITY
  changes), and X-GM-MSGID removes duplicates, so re-running a sync never imports an email twice.
- After 3 sign-in failures in a row we stop trying (so Google doesn't lock the account) and ask you
  to reconnect. Network errors are just retried at the next check.
- The scheduler checks at launch, every 15 minutes and when you press "Check now".
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from . import keystore
from .applications import tx
from .blobs import BlobStore
from .config import Paths
from .db import connect, utcnow
from .gmail_client import AuthError, ConnectionFailed, ImapGmailClient, MailClient, MessageMeta
from .gmail_rules import GmailRules, build_query
from .ids import new_ulid

log = logging.getLogger(__name__)

KIND = "gmail"
SYNC_INTERVAL = timedelta(minutes=15)
MAX_AUTH_FAILURES = 3
PREVIEW_SIZE = 20
HISTORY_SIZE = 30
_ADDRESS = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class NotConnected(RuntimeError):
    pass


def secret_key(account: str) -> str:
    return f"gmail:{account}"


def normalise_address(address: str) -> str:
    address = address.strip().lower()
    if not _ADDRESS.match(address) or len(address) > 254:
        raise ValueError("enter your full Gmail address, e.g. your.name@gmail.com")
    return address


def _summary(m: MessageMeta) -> dict:
    return {"subject": m.subject, "from_name": m.from_name, "from_addr": m.from_addr, "sent_at": m.sent_at}


class GmailService:
    def __init__(
        self,
        paths: Paths,
        device_id: str,
        client_factory: Callable[[], MailClient] = ImapGmailClient,
        interval: timedelta = SYNC_INTERVAL,
        on_new_emails: Callable[[], None] | None = None,
    ):
        self.on_new_emails = on_new_emails
        self.device_id = device_id
        self.client_factory = client_factory
        self.interval = interval
        self.blobs = BlobStore(paths.blobs_dir)
        self.conn: sqlite3.Connection = connect(paths.db_path)  # own connection: syncs run off the API thread
        self.lock = threading.Lock()  # guards self.conn
        self.sync_lock = threading.Lock()  # one sync at a time
        self.progress = {"running": False, "phase": None, "total": 0, "done": 0, "started_at": None}
        self.next_check_at: str | None = None
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ---------- database helpers ----------

    def _row(self) -> sqlite3.Row | None:
        with self.lock:
            return self.conn.execute(
                "SELECT * FROM connection WHERE device_id = ? AND kind = ?", (self.device_id, KIND)
            ).fetchone()

    def _update(self, **fields) -> None:
        fields["updated_at"] = utcnow()
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self.lock:
            self.conn.execute(
                f"UPDATE connection SET {cols} WHERE device_id = ? AND kind = ?",  # noqa: S608 - fixed column names
                (*fields.values(), self.device_id, KIND),
            )

    def _event(self, event: str, detail: str | None = None) -> None:
        with self.lock:
            self.conn.execute(
                "INSERT INTO connection_event (id, device_id, kind, at, event, detail) VALUES (?, ?, ?, ?, ?, ?)",
                (new_ulid(), self.device_id, KIND, utcnow(), event, detail),
            )

    def _require(self, *statuses: str) -> sqlite3.Row:
        row = self._row()
        if row is None or (statuses and row["status"] not in statuses):
            raise NotConnected("Gmail isn't connected on this device.")
        return row

    @staticmethod
    def _rules(row: sqlite3.Row) -> GmailRules:
        return GmailRules.model_validate_json(row["rules_json"])

    def _password(self, account: str) -> str | None:
        return keystore.get_secret(secret_key(account))

    def _open(self, account: str, password: str) -> MailClient:
        client = self.client_factory()
        try:
            client.login(account, password)
        except BaseException:
            client.close()
            raise
        return client

    # ---------- status ----------

    def status(self) -> dict:
        row = self._row()
        with self.lock:
            history = [
                dict(r)
                for r in self.conn.execute(
                    "SELECT at, event, detail FROM connection_event WHERE device_id = ? AND kind = ?"
                    " ORDER BY at DESC, id DESC LIMIT ?",
                    (self.device_id, KIND, HISTORY_SIZE),
                )
            ]
            emails = self.conn.execute(
                "SELECT count(*) FROM email WHERE account = ?", (row["account"] if row else "",)
            ).fetchone()[0]
        connection = None
        if row is not None:
            rules = self._rules(row)
            try:
                query = build_query(rules)
            except ValueError:
                query = None
            connection = {
                "account": row["account"],
                "status": row["status"],
                "rules": json.loads(rules.model_dump_json()),
                "query": query,
                "email_count": emails,
                **{
                    k: row[k]
                    for k in (
                        "last_check_at",
                        "last_success_at",
                        "last_message_at",
                        "auth_failures",
                        "broken_since",
                        "last_error",
                        "last_error_at",
                    )
                },  # fmt: skip
            }
        return {
            "keyring_available": keystore.available(),
            "connection": connection,
            "progress": dict(self.progress),
            "next_check_at": self.next_check_at if row is not None and row["status"] == "connected" else None,
            "history": history,
        }

    # ---------- set up ----------

    def test(self, address: str, password: str) -> dict:
        """Sign in and open All Mail, then sign out. Saves nothing."""
        account = normalise_address(address)
        client = self._open(account, password)
        try:
            client.open_all_mail()
        finally:
            client.close()
        return {"ok": True, "account": account}

    def connect(self, address: str, password: str) -> dict:
        """Test the sign-in, keep the app password in the keyring and start setup (rules come next)."""
        account = normalise_address(address)
        if not keystore.available():
            raise keystore.KeyringUnavailable("no secure OS keyring: OfferSeer won't store your app password")
        self.test(account, password)
        previous = self._row()
        if previous is not None and previous["account"] != account:
            keystore.delete_secret(secret_key(previous["account"]))
        keystore.set_secret(secret_key(account), "".join(password.split()))
        now = utcnow()
        rules_json = previous["rules_json"] if previous is not None else GmailRules().model_dump_json()
        with self.lock, tx(self.conn):
            self.conn.execute(
                "INSERT INTO connection (device_id, kind, account, status, rules_json, created_at, updated_at)"
                " VALUES (?, ?, ?, 'setup', ?, ?, ?)"
                " ON CONFLICT (device_id, kind) DO UPDATE SET account = excluded.account, status = 'setup',"
                " auth_failures = 0, broken_since = NULL, last_error = NULL, last_error_at = NULL,"
                " mailbox = NULL, uidvalidity = NULL, last_uid = NULL, updated_at = excluded.updated_at",
                (self.device_id, KIND, account, rules_json, now, now),
            )
        self._event("connected", account)
        return self.status()

    def preview(self, rules: GmailRules | None = None) -> dict:
        """How many emails the rules match, and the newest few. Downloads headers only."""
        row = self._require("setup", "connected")
        rules = rules or self._rules(row)
        query = build_query(rules)
        password = self._password(row["account"])
        if not password:
            raise NotConnected("The app password is missing from the keyring. Connect Gmail again.")
        client = self._open(row["account"], password)
        try:
            client.open_all_mail()
            uids = client.search(query)
            newest = client.fetch_meta(uids[-PREVIEW_SIZE:]) if uids else []
        finally:
            client.close()
        newest.sort(key=lambda m: m.uid, reverse=True)
        return {"query": query, "count": len(uids), "newest": [_summary(m) for m in newest]}

    def set_rules(self, rules: GmailRules) -> dict:
        row = self._require("setup", "connected", "needs_reconnect")
        build_query(rules)  # refuse rules that match nothing
        if rules.model_dump_json() != row["rules_json"]:
            # New rules can match older mail: search everything again (duplicates are skipped).
            self._update(rules_json=rules.model_dump_json(), last_uid=None)
            if row["status"] != "setup":
                self._event("rules_changed", build_query(rules))
        return self.status()

    def start_import(self, rules: GmailRules | None = None) -> dict:
        if rules is not None:
            self.set_rules(rules)
        row = self._require("setup", "connected")
        if row["status"] == "setup":
            self._update(status="connected")
            self._event("import_started", build_query(self._rules(row)))
        self.trigger()
        return self.status()

    def reconnect(self, password: str) -> dict:
        row = self._require("connected", "needs_reconnect", "disconnected")
        account = row["account"]
        self.test(account, password)
        keystore.set_secret(secret_key(account), "".join(password.split()))
        self._update(status="connected", auth_failures=0, broken_since=None, last_error=None, last_error_at=None)
        self._event("reconnected", account)
        self.trigger()
        return self.status()

    def disconnect(self) -> dict:
        """Forget the app password on this device. Emails already imported stay."""
        row = self._require()
        keystore.delete_secret(secret_key(row["account"]))
        self._update(status="disconnected")
        self._event("disconnected", row["account"])
        return self.status()

    # ---------- sync ----------

    def sync(self) -> dict:
        """One sync pass. Returns {"new": n} or {"skipped": reason}."""
        if not self.sync_lock.acquire(blocking=False):
            return {"skipped": "already running"}
        try:
            row = self._row()
            if row is None or row["status"] != "connected":
                return {"skipped": "not connected"}
            self.progress.update(running=True, phase="signing in", total=0, done=0, started_at=utcnow())
            return self._sync(row)
        finally:
            self.progress.update(running=False, phase=None)
            self.sync_lock.release()

    def _auth_failed(self, row: sqlite3.Row, message: str) -> dict:
        failures = row["auth_failures"] + 1
        now = utcnow()
        self._event("auth_failed", message)
        if failures >= MAX_AUTH_FAILURES:
            self._update(status="needs_reconnect", auth_failures=failures, broken_since=row["broken_since"] or now,
                         last_check_at=now, last_error=message, last_error_at=now)  # fmt: skip
            self._event("needs_reconnect", f"stopped after {failures} failed sign-ins")
        else:
            self._update(auth_failures=failures, broken_since=row["broken_since"] or now, last_check_at=now,
                         last_error=message, last_error_at=now)  # fmt: skip
        return {"skipped": "auth failed"}

    def _sync(self, row: sqlite3.Row) -> dict:
        account = row["account"]
        try:
            password = self._password(account)
        except keystore.KeyringUnavailable as e:
            return self._network_error(row, f"The keyring is locked or unavailable: {e}")
        if not password:
            now = utcnow()
            self._update(status="needs_reconnect", broken_since=row["broken_since"] or now, last_check_at=now,
                         last_error="The app password is missing from the keyring.", last_error_at=now)  # fmt: skip
            self._event("needs_reconnect", "app password missing from the keyring")
            return {"skipped": "no password"}
        try:
            client = self._open(account, password)
        except AuthError as e:
            return self._auth_failed(row, str(e))
        except ConnectionFailed as e:
            return self._network_error(row, str(e))
        try:
            return self._import(row, client)
        except ConnectionFailed as e:
            return self._network_error(row, str(e))
        finally:
            client.close()

    def _network_error(self, row: sqlite3.Row, message: str) -> dict:
        now = utcnow()
        if row["last_error"] != message:  # don't fill the history with the same error every 15 minutes
            self._event("error", message)
        self._update(last_check_at=now, last_error=message, last_error_at=now)
        return {"skipped": "error"}

    def _import(self, row: sqlite3.Row, client: MailClient) -> dict:
        account = row["account"]
        self.progress["phase"] = "searching"
        mailbox, uidvalidity = client.open_all_mail()
        last_uid = row["last_uid"] if row["uidvalidity"] == uidvalidity and row["mailbox"] == mailbox else None
        query = build_query(self._rules(row))
        uids = [u for u in client.search(query) if last_uid is None or u > last_uid]
        # Sign-in worked: clear the failure streak before the (possibly long) download.
        self._update(auth_failures=0, broken_since=None, mailbox=mailbox, uidvalidity=uidvalidity,
                     last_uid=last_uid)  # fmt: skip

        metas = client.fetch_meta(uids) if uids else []
        with self.lock:
            known = {r[0] for r in self.conn.execute("SELECT gm_msgid FROM email")}
        todo = sorted((m for m in metas if m.msgid not in known), key=lambda m: m.uid)
        self.progress.update(phase="downloading", total=len(todo), done=0)

        imported = 0
        for start in range(0, len(todo), 25):
            batch = todo[start : start + 25]
            raws = client.fetch_raw([m.uid for m in batch])
            fetched_at = utcnow()
            with self.lock, tx(self.conn):
                for m in batch:
                    raw = raws.get(m.uid)
                    if raw is None:
                        continue  # deleted between search and download
                    digest = self.blobs.put(raw)
                    sid = new_ulid()
                    cur = self.conn.execute(
                        "INSERT INTO source_item (id, kind, external_id, blob_hash, fetched_at)"
                        " VALUES (?, 'email', ?, ?, ?) ON CONFLICT (kind, external_id) DO NOTHING",
                        (sid, m.msgid, digest, fetched_at),
                    )
                    if cur.rowcount == 0:
                        continue
                    self.conn.execute(
                        "INSERT INTO email (source_item_id, gm_msgid, gm_thrid, account, subject, from_name,"
                        " from_addr, sent_at, labels_json, size) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (sid, m.msgid, m.thrid, account, m.subject, m.from_name, m.from_addr, m.sent_at,
                         json.dumps(m.labels), m.size),
                    )  # fmt: skip
                    imported += 1
                self.conn.execute(
                    "UPDATE connection SET last_uid = ? WHERE device_id = ? AND kind = ?",
                    (batch[-1].uid, self.device_id, KIND),
                )
            self.progress["done"] = start + len(batch)

        now = utcnow()
        with self.lock:
            newest = self.conn.execute("SELECT max(sent_at) FROM email WHERE account = ?", (account,)).fetchone()[0]
        fields = {"last_check_at": now, "last_success_at": now, "last_message_at": newest, "last_error": None,
                  "last_error_at": None}  # fmt: skip
        if uids:
            fields["last_uid"] = max(uids)
        self._update(**fields)
        if imported or row["last_success_at"] is None:
            self._event("synced", f"{imported} new email{'s' if imported != 1 else ''}")
        if imported and self.on_new_emails:
            self.on_new_emails()
        return {"new": imported}

    # ---------- scheduler ----------

    def trigger(self) -> None:
        """Ask the scheduler to check now."""
        self._wake.set()

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._loop, name="gmail-sync", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.sync()
            except Exception:  # keep the scheduler alive whatever happens
                log.exception("gmail sync failed")
            self.next_check_at = (datetime.now(UTC) + self.interval).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            self._wake.wait(self.interval.total_seconds())
            self._wake.clear()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=10)
            self._thread = None

    def close(self) -> None:
        self.stop()
        with self.lock:
            self.conn.close()
