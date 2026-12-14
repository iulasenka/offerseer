"""Entry point. Started by the OfferSeer window as a sidecar process.

Protocol with the window:
1. The core picks a free port on 127.0.0.1 and generates a per-launch token.
2. It prints ONE line to stdout:  OFFERSEER_READY {"port": 51234, "token": "..."}
3. The window keeps the core's stdin open. When the window exits (or crashes), stdin closes and the
   core shuts itself down, so no orphan process is left behind.

Development: --dev-token TOKEN and --port 8765 give fixed values for the browser-only UI (make dev-web).
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import socket
import sys
import threading

import uvicorn

from .app import create_app
from .config import resolve_paths


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _exit_when_stdin_closes(server: uvicorn.Server) -> None:
    def watch() -> None:
        try:
            while sys.stdin.buffer.read(1024):
                pass
        except (OSError, ValueError):
            pass
        server.should_exit = True
        # If graceful shutdown hangs, make sure we really go away.
        threading.Timer(5.0, lambda: os._exit(0)).start()

    threading.Thread(target=watch, name="stdin-watch", daemon=True).start()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="offerseer-core")
    p.add_argument("--data-dir", help="data folder (default: OS app-data folder or $OFFERSEER_DATA_DIR)")
    p.add_argument("--port", type=int, default=0, help="port on 127.0.0.1 (default: random free port)")
    p.add_argument("--dev-token", help="fixed token for development only")
    p.add_argument("--no-stdin-watch", action="store_true", help="keep running when stdin closes (dev)")
    args = p.parse_args(argv)

    token = args.dev_token or secrets.token_urlsafe(32)
    port = args.port or _free_port()
    paths = resolve_paths(args.data_dir)

    config = uvicorn.Config(
        create_app(paths, token),
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
        lifespan="on",
    )
    server = uvicorn.Server(config)
    if not args.no_stdin_watch:
        _exit_when_stdin_closes(server)

    # Announce only once the server is actually accepting connections.
    original_startup = server.startup

    async def startup(sockets=None):
        await original_startup(sockets)
        print("OFFERSEER_READY " + json.dumps({"port": port, "token": token}), flush=True)

    server.startup = startup
    server.run()


if __name__ == "__main__":
    main()
