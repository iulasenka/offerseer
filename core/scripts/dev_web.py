"""`make dev-web`: start a dev core and the Vite UI together; stop both on Ctrl+C.

The core gets a throwaway data folder and a random token that is handed to Vite through
environment variables, so the browser UI can talk to it.
"""

from __future__ import annotations

import argparse
import os
import secrets
import subprocess  # noqa: S404 - fixed commands
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--data-dir", default=str(ROOT / ".offerseer-dev"))
    args = p.parse_args()

    token = secrets.token_urlsafe(32)
    core = subprocess.Popen(  # noqa: S603
        [
            sys.executable,
            "-m",
            "offerseer_core",
            "--port",
            str(args.port),
            "--dev-token",
            token,
            "--data-dir",
            args.data_dir,
            "--no-stdin-watch",
        ],
        cwd=ROOT / "core",
    )
    env = {**os.environ, "VITE_CORE_URL": f"http://127.0.0.1:{args.port}", "VITE_CORE_TOKEN": token}
    npx = "npx.cmd" if os.name == "nt" else "npx"
    try:
        return subprocess.call([npx, "vite"], cwd=ROOT / "app" / "frontend", env=env)  # noqa: S603
    except KeyboardInterrupt:
        return 0
    finally:
        core.terminate()
        core.wait(timeout=10)


if __name__ == "__main__":
    raise SystemExit(main())
