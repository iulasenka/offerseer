"""The state machine must match DESIGN.md §3.4a exactly."""

import pytest

from offerseer_core.stages import (
    ACTIVE,
    CLOSED,
    FUNNEL,
    PAUSED,
    STAGES,
    allowed_moves,
    closed_from_after,
    furthest,
    is_allowed,
)


def targets(stage, closed_from=None):
    return {m.to for m in allowed_moves(stage, closed_from)}


def test_fifteen_stages():
    assert len(STAGES) == 15 and len(set(STAGES)) == 15


def test_every_stage_has_moves():
    for s in STAGES:
        assert allowed_moves(s, "Screening"), s


def test_saved():
    assert targets("Saved") == {"Applied", "Acknowledged", "Screening", "Interviewing", "Final round", "Offer",
                                "Not pursued"}  # fmt: skip


@pytest.mark.parametrize("stage", ACTIVE)
def test_withdraw_pause_and_close_from_every_active_stage(stage):
    assert {"Withdrawn", "On hold", "Ghosted", "Rejected", "Position closed"} <= targets(stage)


def test_automatic_order_is_forward_only():
    assert targets("Interviewing") & {"Applied", "Acknowledged", "Screening", "Approached", "Saved"} == set()
    assert "Final round" in targets("Screening")  # skipping is allowed


def test_approached_is_entry_only():
    for s in STAGES:
        if s not in ("Rejected", "Withdrawn", "Position closed", "Accepted", "On hold", "Ghosted"):
            assert "Approached" not in targets(s, "Applied"), s
    assert {"Applied", "Screening"} <= targets("Approached")


def test_only_offer_can_be_accepted():
    for s in STAGES:
        assert ("Accepted" in targets(s)) == (s == "Offer"), s


@pytest.mark.parametrize("stage", ["Rejected", "Withdrawn", "Position closed"])
def test_every_closed_state_reopens_into_the_active_band(stage):
    assert targets(stage) == set(ACTIVE)


def test_accepted_can_reopen_or_be_rejected():
    assert targets("Accepted", "Offer") == set(ACTIVE) | {"Rejected"}  # the offer can still be withdrawn
    assert closed_from_after("Accepted", "Offer", "Rejected") == "Offer"


def test_not_pursued_reopens_to_saved():
    assert targets("Not pursued") == {"Saved"}


def test_on_hold_resumes_at_same_stage_or_later_and_can_withdraw():
    assert targets("On hold", "Interviewing") == {"Interviewing", "Final round", "Offer", "Withdrawn"}


def test_ghosted():
    assert targets("Ghosted", "Acknowledged") == {
        "Acknowledged", "Screening", "Interviewing", "Final round", "Offer", "Rejected", "Withdrawn",
    }  # fmt: skip
    assert "Approached" in targets("Ghosted", "Approached")


def test_withdrawn_reached_from_every_active_and_paused_stage():
    sources = [s for s in STAGES if is_allowed(s, "Screening", "Withdrawn")]
    assert set(sources) == set(ACTIVE) | set(PAUSED)


def test_closed_from_tracking():
    assert closed_from_after("Offer", None, "Withdrawn") == "Offer"  # offer turned down
    assert closed_from_after("Ghosted", "Acknowledged", "Rejected") == "Acknowledged"
    assert closed_from_after("Rejected", "Screening", "Screening") is None
    assert closed_from_after("Saved", None, "Not pursued") == "Saved"


def test_furthest():
    assert furthest(["Applied", "Acknowledged", "Ghosted"]) == "Acknowledged"
    assert furthest(["Approached", "Screening", "Rejected", "Applied"]) == "Screening"
    assert furthest(["Not pursued"]) == "Saved"
    assert FUNNEL[-1] == "Accepted" and set(CLOSED) & set(ACTIVE) == set()
