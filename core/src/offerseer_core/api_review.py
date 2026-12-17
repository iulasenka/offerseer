"""HTTP routes for email processing and the review queue (Stage 3), and the local AI settings."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from . import applications as apps
from .llm import LocalAISettings
from .state import Core
from .triage import ReviewDecision, TriageError, get_local_ai, set_local_ai

router = APIRouter(prefix="/api")


def _not_found(sid: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"no email {sid}")


@router.get("/triage/status")
def triage_status(s: Core) -> dict:
    return s.triage.status()


@router.post("/triage/run")
def triage_run(s: Core) -> dict:
    """Process new emails now, in the background."""
    s.triage.trigger()
    return s.triage.status()


@router.get("/review")
def review_list(s: Core) -> dict:
    return {"items": s.triage.review_items()}


@router.get("/review/{sid}")
def review_item(sid: str, s: Core) -> dict:
    try:
        return s.triage.review_item(sid)
    except apps.NotFound as e:
        raise _not_found(sid) from e


@router.post("/review/{sid}/confirm")
def review_confirm(sid: str, body: ReviewDecision, s: Core) -> dict:
    try:
        return s.triage.confirm(sid, body)
    except apps.NotFound as e:
        raise _not_found(sid) from e
    except (apps.InvalidMove, TriageError) as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.post("/emails/{sid}/send-to-review")
def send_to_review(sid: str, s: Core) -> dict:
    try:
        return s.triage.send_to_review(sid)
    except apps.NotFound as e:
        raise _not_found(sid) from e


@router.get("/settings/local-ai")
def local_ai(s: Core) -> dict:
    with s.lock:
        return get_local_ai(s.conn).model_dump()


@router.put("/settings/local-ai")
def update_local_ai(body: LocalAISettings, s: Core) -> dict:
    with s.lock:
        set_local_ai(s.conn, body)
    return body.model_dump()


@router.post("/settings/local-ai/test")
def test_local_ai(s: Core) -> dict:
    with s.lock:
        settings = get_local_ai(s.conn)
    return s.triage.ollama_factory(settings).check()
