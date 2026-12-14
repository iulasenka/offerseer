"""Local HTTP API used by the OfferSeer window.

Security model:
- Listens on 127.0.0.1 only, on a random free port.
- Every request must carry the per-launch token (Authorization: Bearer <token>). The token is
  generated at launch and handed to the window over the sidecar's stdout, never on the command line.
- CORS only for the app's own origins (Wails webview, and the dev servers in development).
"""

from __future__ import annotations

import hmac
import sqlite3
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import __version__, keystore
from .config import Paths
from .db import connect, migrate, schema_version
from .device import detect_hardware, get_device, local_device_id, register_local_device, set_profile_override

ALLOWED_ORIGINS = [
    "wails://wails",  # Wails webview on Linux
    "http://wails.localhost",  # Wails webview on Windows (WebView2)
    "https://wails.localhost",
    "http://wails.localhost:34115",  # `wails dev`
    "http://localhost:34115",
    "http://127.0.0.1:34115",
    "http://localhost:1420",  # Vite dev server (make dev-web)
    "http://127.0.0.1:1420",
]


class State:
    def __init__(self, paths: Paths, token: str):
        self.paths = paths.ensure()
        self.token = token
        self.lock = threading.Lock()
        self.conn: sqlite3.Connection = connect(paths.db_path)
        self.applied_migrations = migrate(self.conn)
        self.hardware = detect_hardware()
        self.device_id = local_device_id(paths.data_dir)
        register_local_device(self.conn, self.device_id, self.hardware)

    def close(self) -> None:
        self.conn.close()


def _core(request: Request) -> State:
    return request.app.state.core


Core = Annotated[State, Depends(_core)]


class ProfileUpdate(BaseModel):
    profile_override: Literal["compute", "light"] | None


def create_app(paths: Paths, token: str) -> FastAPI:
    if len(token) < 32:
        raise ValueError("token too short")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.core = State(paths, token)
        try:
            yield
        finally:
            app.state.core.close()

    app = FastAPI(
        title="OfferSeer core",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def require_token(request: Request, call_next):
        if request.method == "OPTIONS":  # CORS preflight carries no credentials
            return await call_next(request)
        auth = request.headers.get("authorization", "")
        supplied = auth.removeprefix("Bearer ").strip() if auth.startswith("Bearer ") else ""
        if not hmac.compare_digest(supplied.encode(), token.encode()):
            return JSONResponse({"detail": "missing or invalid token"}, status_code=401)
        return await call_next(request)

    @app.get("/api/health")
    def health(s: Core) -> dict:
        with s.lock:
            version = schema_version(s.conn)
        return {"status": "ok", "version": __version__, "schema_version": version}

    @app.get("/api/settings")
    def settings(s: Core) -> dict:
        with s.lock:
            device = get_device(s.conn, s.device_id)
            version = schema_version(s.conn)
        return {
            "version": __version__,
            "schema_version": version,
            "data_dir": str(s.paths.data_dir),
            "db_path": str(s.paths.db_path),
            "device": {
                "id": device["id"],
                "name": device["name"],
                "profile": device["profile"],
                "detected_profile": device["detected_profile"],
                "profile_override": device["profile_override"],
            },
            "hardware": {"os": s.hardware.os, "ram_gb": s.hardware.ram_gb, "gpu": s.hardware.gpu},
            "keyring": {"backend": keystore.backend_name(), "available": keystore.available()},
        }

    @app.put("/api/settings/device-profile")
    def update_profile(body: ProfileUpdate, s: Core) -> dict:
        with s.lock:
            set_profile_override(s.conn, s.device_id, body.profile_override)
            device = get_device(s.conn, s.device_id)
        return {"profile": device["profile"], "profile_override": device["profile_override"]}

    @app.post("/api/settings/keyring-test")
    def keyring_test() -> dict:
        return keystore.self_test()

    @app.exception_handler(keystore.KeyringUnavailable)
    async def keyring_unavailable(_: Request, exc: keystore.KeyringUnavailable) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=503)

    return app
