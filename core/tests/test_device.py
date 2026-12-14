import json

from offerseer_core import db
from offerseer_core.device import (
    Hardware,
    get_device,
    local_device_id,
    profile_for,
    register_local_device,
    set_profile_override,
)

WORKSTATION = Hardware(os="Linux", ram_gb=31.2, gpu="NVIDIA GeForce RTX 3080")
SURFACE = Hardware(os="Windows 11", ram_gb=7.8, gpu=None)


def test_profiles():
    assert profile_for(WORKSTATION) == "compute"
    assert profile_for(SURFACE) == "light"
    assert profile_for(Hardware(os="Linux", ram_gb=8, gpu="NVIDIA T400")) == "light"  # GPU but too little RAM
    assert profile_for(Hardware(os="Linux", ram_gb=64, gpu=None)) == "light"


def test_local_device_id_is_stable_and_local(tmp_path):
    a = local_device_id(tmp_path)
    assert local_device_id(tmp_path) == a
    assert json.loads((tmp_path / "device.json").read_text())["device_id"] == a


def test_local_device_id_replaces_corrupt_file(tmp_path):
    (tmp_path / "device.json").write_text('{"device_id": "nope"}')
    assert local_device_id(tmp_path) != "nope"


def test_register_and_override(tmp_path):
    conn = db.connect(tmp_path / "x.sqlite3")
    db.migrate(conn)
    register_local_device(conn, "01J0000000000000000000000A", SURFACE)
    assert get_device(conn, "01J0000000000000000000000A")["profile"] == "light"
    set_profile_override(conn, "01J0000000000000000000000A", "compute")
    assert get_device(conn, "01J0000000000000000000000A")["profile"] == "compute"
    # Next launch re-detects hardware but keeps your override.
    register_local_device(conn, "01J0000000000000000000000A", SURFACE)
    d = get_device(conn, "01J0000000000000000000000A")
    assert (d["profile"], d["detected_profile"]) == ("compute", "light")
    set_profile_override(conn, "01J0000000000000000000000A", None)
    assert get_device(conn, "01J0000000000000000000000A")["profile"] == "light"
