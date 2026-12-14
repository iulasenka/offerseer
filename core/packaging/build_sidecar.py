"""Build the core as a folder (PyInstaller --onedir) for bundling into the app.

--onedir rather than --onefile: no unpacking to a temp folder on every launch (faster start on the
Surface) and fewer antivirus false positives.

Output: app/src-tauri/resources/offerseer-core/offerseer-core[.exe]
Usage:  uv run python packaging/build_sidecar.py
"""

from pathlib import Path

import PyInstaller.__main__

CORE = Path(__file__).resolve().parent.parent
OUT = CORE.parent / "app" / "src-tauri" / "resources"

PyInstaller.__main__.run(
    [
        str(CORE / "packaging" / "entry.py"),
        "--name",
        "offerseer-core",
        "--onedir",
        "--noconfirm",
        "--clean",
        "--console",  # stdout carries the ready line; the window hides the console on Windows
        "--distpath",
        str(OUT),
        "--workpath",
        str(CORE / "build"),
        "--specpath",
        str(CORE / "build"),
        "--collect-data",
        "offerseer_core",  # SQL migrations
        "--collect-submodules",
        "uvicorn",
        "--collect-submodules",
        "keyring.backends",
        "--copy-metadata",
        "keyring",  # keyring finds its backends via entry points
    ]
)
