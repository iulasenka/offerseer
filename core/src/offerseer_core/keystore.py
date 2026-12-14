"""Secrets (app passwords, tokens) live only in the OS keyring.

Linux: Secret Service (GNOME Keyring / KWallet). Windows: Credential Manager.
If no secure keyring is available we refuse to store secrets: there is no plain-text fallback.
"""

from __future__ import annotations

import keyring
import keyring.errors
from keyring.backends import fail

from .ids import new_ulid

SERVICE = "OfferSeer"


class KeyringUnavailable(RuntimeError):
    pass


def backend_name() -> str:
    kr = keyring.get_keyring()
    return f"{type(kr).__module__}.{type(kr).__name__}"


def available() -> bool:
    kr = keyring.get_keyring()
    if isinstance(kr, fail.Keyring):
        return False
    # keyrings.alt plaintext/encrypted-file backends store secrets on disk: not acceptable.
    return not type(kr).__module__.startswith("keyrings.alt")


def _require() -> None:
    if not available():
        raise KeyringUnavailable(f"no secure OS keyring (backend: {backend_name()})")


def set_secret(name: str, value: str) -> None:
    _require()
    keyring.set_password(SERVICE, name, value)


def get_secret(name: str) -> str | None:
    _require()
    return keyring.get_password(SERVICE, name)


def delete_secret(name: str) -> None:
    _require()
    try:
        keyring.delete_password(SERVICE, name)
    except keyring.errors.PasswordDeleteError:
        pass


def self_test() -> dict:
    """Write, read back and delete a throwaway secret. Leaves nothing behind."""
    result = {"backend": backend_name(), "available": available(), "ok": False, "error": None}
    if not result["available"]:
        result["error"] = "No secure OS keyring found. On Linux, install and unlock GNOME Keyring."
        return result
    name = f"selftest-{new_ulid()}"
    value = new_ulid()
    try:
        set_secret(name, value)
        result["ok"] = get_secret(name) == value
    except Exception as exc:  # noqa: BLE001 - report any backend failure to the UI
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        try:
            delete_secret(name)
        except Exception:  # noqa: BLE001, S110
            pass
    return result
