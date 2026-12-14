"""Per-launch state shared by the API routes: database connection, paths, device."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request

from .config import Paths
from .db import connect, migrate
from .device import detect_hardware, local_device_id, register_local_device
from .gmail_client import ImapGmailClient, MailClient
from .gmail_sync import GmailService
from .llm import Ollama
from .triage import Triage


class State:
    def __init__(
        self,
        paths: Paths,
        token: str,
        mail_client_factory: Callable[[], MailClient] = ImapGmailClient,
        ollama_factory: Callable[..., Ollama] = Ollama,
    ):
        self.paths = paths.ensure()
        self.token = token
        self.lock = threading.Lock()
        self.conn: sqlite3.Connection = connect(paths.db_path)
        self.applied_migrations = migrate(self.conn)
        self.hardware = detect_hardware()
        self.device_id = local_device_id(paths.data_dir)
        register_local_device(self.conn, self.device_id, self.hardware)
        self.triage = Triage(paths, self.device_id, ollama_factory)
        self.gmail = GmailService(paths, self.device_id, mail_client_factory, on_new_emails=self.triage.trigger)

    def close(self) -> None:
        self.gmail.close()
        self.triage.close()
        self.conn.close()


def _core(request: Request) -> State:
    return request.app.state.core


Core = Annotated[State, Depends(_core)]
