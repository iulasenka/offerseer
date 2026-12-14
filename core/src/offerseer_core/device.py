"""Device identity and profile.

compute: has an NVIDIA GPU and >= 16 GB RAM (the workstation). Runs local AI.
light:   anything else (the Surface Pro 7). Skips heavy AI and waits for the workstation.
"""

from __future__ import annotations

import json
import platform
import shutil
import socket
import sqlite3
import subprocess  # noqa: S404 - fixed command, no user input
from dataclasses import dataclass
from pathlib import Path

import psutil

from .db import utcnow
from .ids import is_ulid, new_ulid

COMPUTE_MIN_RAM_GB = 16


@dataclass(frozen=True)
class Hardware:
    os: str
    ram_gb: float
    gpu: str | None


def detect_hardware() -> Hardware:
    return Hardware(
        os=f"{platform.system()} {platform.release()}",
        ram_gb=round(psutil.virtual_memory().total / 1024**3, 1),
        gpu=_nvidia_gpu(),
    )


def _nvidia_gpu() -> str | None:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run(  # noqa: S603 - absolute path from which(), fixed args
            [exe, "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return out.splitlines()[0].strip() if out else None


def profile_for(hw: Hardware) -> str:
    return "compute" if hw.gpu and hw.ram_gb >= COMPUTE_MIN_RAM_GB else "light"


def local_device_id(data_dir: Path) -> str:
    """This device's id, kept in device.json in the local data folder (never synced)."""
    path = data_dir / "device.json"
    if path.exists():
        device_id = json.loads(path.read_text(encoding="utf-8")).get("device_id", "")
        if is_ulid(device_id):
            return device_id
    device_id = new_ulid()
    path.write_text(json.dumps({"device_id": device_id}), encoding="utf-8")
    return device_id


def register_local_device(conn: sqlite3.Connection, device_id: str, hw: Hardware) -> None:
    """Insert this device on first launch; refresh its detected profile on later launches."""
    now = utcnow()
    conn.execute(
        "INSERT INTO device (id, name, detected_profile, created_at, updated_at) VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT (id) DO UPDATE SET detected_profile = excluded.detected_profile, "
        "updated_at = CASE WHEN device.detected_profile <> excluded.detected_profile "
        "THEN excluded.updated_at ELSE device.updated_at END",
        (device_id, socket.gethostname(), profile_for(hw), now, now),
    )


def get_device(conn: sqlite3.Connection, device_id: str) -> dict:
    row = conn.execute("SELECT * FROM device WHERE id = ?", (device_id,)).fetchone()
    if row is None:
        raise LookupError(device_id)
    d = dict(row)
    d["profile"] = d["profile_override"] or d["detected_profile"]
    return d


def set_profile_override(conn: sqlite3.Connection, device_id: str, profile: str | None) -> None:
    if profile not in (None, "compute", "light"):
        raise ValueError(profile)
    conn.execute(
        "UPDATE device SET profile_override = ?, updated_at = ? WHERE id = ?",
        (profile, utcnow(), device_id),
    )
