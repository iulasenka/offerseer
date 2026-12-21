"""HTTP route for the Dashboard (Stage 4)."""

from __future__ import annotations

from fastapi import APIRouter

from . import analytics
from . import applications as apps
from .state import Core

router = APIRouter(prefix="/api")


@router.get("/analytics")
def get_analytics(s: Core) -> dict:
    with s.lock:
        apps.run_ghost_timer(s.conn)  # as for the list: the Dashboard may be the first screen you open
        return analytics.dashboard(s.conn)
