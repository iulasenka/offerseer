"""Application stages and the moves between them (DESIGN.md §3.4a).

This module is the single source of truth for the state machine: the API refuses any move that
`allowed_moves` does not list, except explicit corrections ("fix a mistake"), which may set any stage.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

STAGES: tuple[str, ...] = (
    "Saved", "Approached",
    "Applied", "Acknowledged", "Screening", "Interviewing", "Final round", "Offer",
    "Accepted",
    "On hold", "Ghosted",
    "Rejected", "Withdrawn", "Position closed", "Not pursued",
)  # fmt: skip

START = ("Saved",)
ACTIVE = ("Approached", "Applied", "Acknowledged", "Screening", "Interviewing", "Final round", "Offer")
PAUSED = ("On hold", "Ghosted")
CLOSED = ("Accepted", "Rejected", "Withdrawn", "Position closed", "Not pursued")
# Stages that can be reopened back into the active band.
REOPENABLE = ("Accepted", "Rejected", "Withdrawn", "Position closed")
# The pipeline funnel on the Applications screen.
FUNNEL = ("Applied", "Acknowledged", "Screening", "Interviewing", "Final round", "Offer", "Accepted")

# Order along the pipeline. Paused and closed stages have no rank of their own.
RANK = {s: i for i, s in enumerate(("Saved", "Approached", *FUNNEL))}

# Moves out of an active stage that leave the band.
_LEAVE_ACTIVE = ("Withdrawn", "On hold", "Ghosted", "Rejected", "Position closed")

MoveKind = Literal["forward", "accept", "pause", "close", "resume", "reopen"]


@dataclass(frozen=True)
class Move:
    to: str
    kind: MoveKind


def is_stage(stage: str) -> bool:
    return stage in RANK or stage in PAUSED or stage in CLOSED


def _forward_from(rank: int, *, include_same: bool = False) -> list[str]:
    """Active stages further along than `rank` (Approached is only ever an entry point)."""
    return [s for s in ACTIVE if s != "Approached" and (RANK[s] > rank or (include_same and RANK[s] == rank))]


def allowed_moves(current: str, closed_from: str | None = None) -> list[Move]:
    """Moves you can make from `current`. `closed_from` is the last active stage before a pause or close."""
    if current == "Saved":
        return [Move(s, "forward") for s in _forward_from(RANK["Saved"])] + [Move("Not pursued", "close")]

    if current in ACTIVE:
        moves = [Move(s, "forward") for s in _forward_from(RANK[current])]
        if current == "Offer":
            moves.append(Move("Accepted", "accept"))
        for s in _LEAVE_ACTIVE:
            moves.append(Move(s, "pause" if s in PAUSED else "close"))
        return moves

    if current in PAUSED:
        back = closed_from if closed_from in ACTIVE else "Applied"
        moves = []
        if back == "Approached":
            moves.append(Move("Approached", "resume"))
        moves += [Move(s, "resume") for s in _forward_from(RANK[back], include_same=True)]
        if current == "Ghosted":
            moves.append(Move("Rejected", "close"))  # late rejection
        moves.append(Move("Withdrawn", "close"))
        return moves

    if current in REOPENABLE:
        moves = [Move(s, "reopen") for s in ACTIVE]
        if current == "Accepted":
            moves.append(Move("Rejected", "close"))  # offer withdrawn after you accepted
        return moves

    if current == "Not pursued":
        return [Move("Saved", "reopen")]

    raise ValueError(f"unknown stage: {current}")


def is_allowed(current: str, closed_from: str | None, to: str) -> bool:
    return any(m.to == to for m in allowed_moves(current, closed_from))


def closed_from_after(current: str, closed_from: str | None, to: str) -> str | None:
    """Value of closed_from_stage after moving `current` -> `to`."""
    if to in ACTIVE or to in START:
        return None
    if current in ACTIVE or current in START:
        return current  # leaving the band: remember where from
    return closed_from  # e.g. Ghosted -> Rejected keeps the active stage before the pause


def furthest(stages: list[str]) -> str:
    """Furthest pipeline stage among `stages` (paused/closed stages don't count)."""
    ranked = [s for s in stages if s in RANK]
    return max(ranked, key=RANK.__getitem__) if ranked else "Saved"
