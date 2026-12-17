"""HTTP routes for applications (Stage 1: the manual tracker)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from . import applications as apps
from .schemas import (
    ApplicationCreate,
    ApplicationFields,
    GhostingSettings,
    IdsRequest,
    MergeRequest,
    MoveRequest,
    NoteRequest,
)
from .stages import ACTIVE, CLOSED, FUNNEL, PAUSED, STAGES
from .state import Core

router = APIRouter(prefix="/api")


def _not_found(app_id: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"no application {app_id}")


@router.get("/stages")
def stages() -> dict:
    return {"stages": list(STAGES), "active": list(ACTIVE), "paused": list(PAUSED), "closed": list(CLOSED),
            "funnel": list(FUNNEL)}  # fmt: skip


@router.get("/applications")
def list_applications(s: Core) -> dict:
    with s.lock:
        ghosted = apps.run_ghost_timer(s.conn)  # cheap: < 200 applications
        return {"applications": apps.list_applications(s.conn), "newly_ghosted": ghosted}


@router.post("/applications", status_code=201)
def create_application(body: ApplicationCreate, s: Core) -> dict:
    with s.lock:
        try:
            app_id = apps.create_application(s.conn, body)
        except apps.InvalidMove as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        apps.run_ghost_timer(s.conn)  # a back-dated application may already be ghosted
        return apps.get_application(s.conn, app_id)


@router.get("/applications/export.csv")
def export_csv(s: Core) -> Response:
    with s.lock:
        body = apps.export_csv(s.conn)
    return Response(content=body, media_type="text/csv; charset=utf-8")


@router.get("/applications/suggestions")
def suggestions(s: Core) -> dict:
    with s.lock:
        return apps.suggestions(s.conn)


@router.get("/applications/duplicates")
def duplicates(s: Core) -> dict:
    """Groups of applications that look like the same one."""
    with s.lock:
        return {"groups": apps.find_duplicates(s.conn)}


@router.post("/applications/not-duplicates")
def not_duplicates(body: IdsRequest, s: Core) -> dict:
    with s.lock:
        apps.not_duplicates(s.conn, body.ids)
        return {"groups": apps.find_duplicates(s.conn)}


@router.post("/applications/{app_id}/merge")
def merge(app_id: str, body: MergeRequest, s: Core) -> dict:
    with s.lock:
        try:
            result = apps.merge_applications(s.conn, app_id, body.merge_ids, company=body.company,
                                             role_title=body.role_title)  # fmt: skip
        except apps.NotFound as e:
            raise _not_found(str(e)) from e
        except apps.InvalidMove as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        return {**apps.get_application(s.conn, app_id), **result}


@router.get("/applications/{app_id}")
def get_application(app_id: str, s: Core) -> dict:
    with s.lock:
        try:
            return apps.get_application(s.conn, app_id)
        except apps.NotFound as e:
            raise _not_found(app_id) from e


@router.put("/applications/{app_id}")
def update_application(app_id: str, body: ApplicationFields, s: Core) -> dict:
    with s.lock:
        try:
            apps.update_application(s.conn, app_id, body)
            return apps.get_application(s.conn, app_id)
        except apps.NotFound as e:
            raise _not_found(app_id) from e


@router.delete("/applications/{app_id}", status_code=204)
def delete_application(app_id: str, s: Core) -> Response:
    with s.lock:
        try:
            apps.delete_application(s.conn, app_id)
        except apps.NotFound as e:
            raise _not_found(app_id) from e
    return Response(status_code=204)


@router.post("/applications/{app_id}/moves")
def move(app_id: str, body: MoveRequest, s: Core) -> dict:
    with s.lock:
        try:
            apps.move(s.conn, app_id, body.to_stage, occurred_on=body.occurred_on, note=body.note,
                      correction=body.correction)  # fmt: skip
        except apps.NotFound as e:
            raise _not_found(app_id) from e
        except apps.InvalidMove as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        apps.run_ghost_timer(s.conn)
        return apps.get_application(s.conn, app_id)


@router.post("/applications/{app_id}/notes", status_code=201)
def add_note(app_id: str, body: NoteRequest, s: Core) -> dict:
    with s.lock:
        try:
            apps.add_note(s.conn, app_id, body.text, body.occurred_on)
            return apps.get_application(s.conn, app_id)
        except apps.NotFound as e:
            raise _not_found(app_id) from e
        except apps.InvalidMove as e:
            raise HTTPException(status_code=422, detail=str(e)) from e


@router.delete("/applications/{app_id}/notes/{note_id}")
def delete_note(app_id: str, note_id: str, s: Core) -> dict:
    with s.lock:
        try:
            apps.delete_note(s.conn, app_id, note_id)
            return apps.get_application(s.conn, app_id)
        except apps.NotFound as e:
            raise HTTPException(status_code=404, detail="note not found") from e


@router.get("/settings/ghosting")
def get_ghosting(s: Core) -> GhostingSettings:
    with s.lock:
        return apps.get_ghosting(s.conn)


@router.put("/settings/ghosting")
def set_ghosting(body: GhostingSettings, s: Core) -> GhostingSettings:
    with s.lock:
        apps.set_ghosting(s.conn, body)
        return apps.get_ghosting(s.conn)
