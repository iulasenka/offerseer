import keyring
import pytest
from keyring.backends import fail

from offerseer_core import keystore


def test_round_trip(memory_keyring):
    keystore.set_secret("gmail", "app-password")
    assert keystore.get_secret("gmail") == "app-password"
    assert memory_keyring.store == {("OfferSeer", "gmail"): "app-password"}
    keystore.delete_secret("gmail")
    assert keystore.get_secret("gmail") is None


def test_self_test_leaves_nothing_behind(memory_keyring):
    result = keystore.self_test()
    assert result["ok"] and result["error"] is None
    assert memory_keyring.store == {}


def test_no_plaintext_fallback():
    previous = keyring.get_keyring()
    keyring.set_keyring(fail.Keyring())
    try:
        assert not keystore.available()
        with pytest.raises(keystore.KeyringUnavailable):
            keystore.set_secret("gmail", "x")
        assert keystore.self_test()["ok"] is False
    finally:
        keyring.set_keyring(previous)
