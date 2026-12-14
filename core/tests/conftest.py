import keyring
import pytest
from fastapi.testclient import TestClient
from keyring.backend import KeyringBackend

from offerseer_core.app import create_app
from offerseer_core.config import resolve_paths

TOKEN = "t" * 43


class MemoryKeyring(KeyringBackend):
    """In-memory stand-in for the OS keyring, so tests never touch your real one."""

    priority = 1

    def __init__(self):
        super().__init__()
        self.store = {}

    def set_password(self, service, username, password):
        self.store[(service, username)] = password

    def get_password(self, service, username):
        return self.store.get((service, username))

    def delete_password(self, service, username):
        self.store.pop((service, username), None)


@pytest.fixture
def memory_keyring():
    previous = keyring.get_keyring()
    kr = MemoryKeyring()
    keyring.set_keyring(kr)
    yield kr
    keyring.set_keyring(previous)


@pytest.fixture
def paths(tmp_path):
    return resolve_paths(tmp_path / "data")


@pytest.fixture
def client(paths, memory_keyring):
    with TestClient(create_app(paths, TOKEN)) as c:
        c.headers["Authorization"] = f"Bearer {TOKEN}"
        yield c
