"""Runs the real core process the way the window does."""

import json
import subprocess
import sys
import urllib.error
import urllib.request

import pytest


@pytest.fixture
def sidecar(tmp_path):
    proc = subprocess.Popen(  # noqa: S603 - our own module, fixed args
        [sys.executable, "-m", "offerseer_core", "--data-dir", str(tmp_path / "data")],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    yield proc
    if proc.poll() is None:
        proc.kill()
        proc.wait()


def _ready(proc) -> dict:
    line = proc.stdout.readline()
    assert line.startswith("OFFERSEER_READY "), line
    return json.loads(line.removeprefix("OFFERSEER_READY "))


def _get(port: int, token: str | None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/health")  # noqa: S310 - localhost only
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    return urllib.request.urlopen(req, timeout=5)  # noqa: S310


def test_ready_line_token_and_exit_on_stdin_close(sidecar):
    info = _ready(sidecar)
    assert len(info["token"]) >= 32
    assert json.load(_get(info["port"], info["token"]))["status"] == "ok"
    with pytest.raises(urllib.error.HTTPError) as err:
        _get(info["port"], None)
    assert err.value.code == 401

    sidecar.stdin.close()  # what happens when the window exits or crashes
    assert sidecar.wait(timeout=10) == 0


def test_token_not_on_command_line(sidecar):
    info = _ready(sidecar)
    import psutil

    assert info["token"] not in " ".join(psutil.Process(sidecar.pid).cmdline())
