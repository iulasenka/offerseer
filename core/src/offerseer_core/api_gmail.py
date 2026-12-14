"""HTTP routes for the Gmail connection (Stage 2)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .gmail_client import AuthError, ConnectionFailed
from .gmail_rules import GmailRules
from .gmail_sync import NotConnected
from .state import Core

router = APIRouter(prefix="/api/gmail")


class Credentials(BaseModel):
    address: str = Field(min_length=3, max_length=254)
    app_password: str = Field(min_length=1, max_length=200)


class Password(BaseModel):
    app_password: str = Field(min_length=1, max_length=200)


class RulesBody(BaseModel):
    rules: GmailRules | None = None


def _call(fn: Callable[..., Any], *args) -> Any:
    """Turn the service's errors into answers the window can show as they are."""
    try:
        return fn(*args)
    except AuthError as e:
        raise HTTPException(status_code=400, detail={"kind": "auth", "message": str(e)}) from e
    except ConnectionFailed as e:
        raise HTTPException(status_code=502, detail={"kind": "network", "message": str(e)}) from e
    except NotConnected as e:
        raise HTTPException(status_code=409, detail={"kind": "not_connected", "message": str(e)}) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail={"kind": "invalid", "message": str(e)}) from e


@router.get("/status")
def status(s: Core) -> dict:
    return s.gmail.status()


@router.post("/test")
def test(body: Credentials, s: Core) -> dict:
    return _call(s.gmail.test, body.address, body.app_password)


@router.post("/connect")
def connect(body: Credentials, s: Core) -> dict:
    return _call(s.gmail.connect, body.address, body.app_password)


@router.post("/preview")
def preview(body: RulesBody, s: Core) -> dict:
    return _call(s.gmail.preview, body.rules)


@router.put("/rules")
def set_rules(body: GmailRules, s: Core) -> dict:
    return _call(s.gmail.set_rules, body)


@router.post("/import")
def start_import(body: RulesBody, s: Core) -> dict:
    return _call(s.gmail.start_import, body.rules)


@router.post("/reconnect")
def reconnect(body: Password, s: Core) -> dict:
    return _call(s.gmail.reconnect, body.app_password)


@router.post("/disconnect")
def disconnect(s: Core) -> dict:
    return _call(s.gmail.disconnect)


@router.post("/sync")
def sync_now(s: Core) -> dict:
    """Check now, in the background. Poll /status for progress."""
    s.gmail.trigger()
    return s.gmail.status()
