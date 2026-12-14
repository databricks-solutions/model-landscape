from __future__ import annotations

import pytest

from model_landscape.services.incident_triage import (
    TriageState,
    build_triage_state,
    validate_action,
)

KEY = ("fraud", "amount", "psi")
EPISODES = {KEY: "2026-01-21"}


def _action(action: str, created_at: str, *, episode: str = "2026-01-21", **extra) -> dict:
    return {
        "action_id": created_at,
        "model_key": KEY[0],
        "feature_name": KEY[1],
        "metric_name": KEY[2],
        "episode_window_end": episode,
        "action": action,
        "actor": extra.pop("actor", "a@x.com"),
        "created_at": created_at,
        **extra,
    }


def test_actions_fold_in_created_order() -> None:
    actions = [
        _action("assign", "2026-01-22 10:02:00", assignee="b@x.com"),
        _action("acknowledge", "2026-01-22 10:00:00", actor="a@x.com"),
        _action("note", "2026-01-22 10:03:00", note="Upstream schema change", actor="c@x.com"),
    ]

    state = build_triage_state(actions, EPISODES)[KEY]

    assert state.acknowledged is True
    assert state.acknowledged_by == "a@x.com"
    assert state.assignee == "b@x.com"
    assert state.last_note == "Upstream schema change"
    assert state.last_note_by == "c@x.com"
    assert state.last_action_at == "2026-01-22 10:03:00"


def test_unacknowledge_and_unassign_clear_state() -> None:
    actions = [
        _action("acknowledge", "2026-01-22 10:00:00"),
        _action("assign", "2026-01-22 10:01:00", assignee="b@x.com"),
        _action("unacknowledge", "2026-01-22 10:02:00"),
        _action("unassign", "2026-01-22 10:03:00"),
    ]

    state = build_triage_state(actions, EPISODES)[KEY]

    assert state.acknowledged is False
    assert state.acknowledged_by == ""
    assert state.assignee == ""


def test_actions_from_previous_episode_are_ignored() -> None:
    actions = [_action("acknowledge", "2026-01-10 10:00:00", episode="2026-01-09")]

    assert build_triage_state(actions, EPISODES) == {}


def test_actions_for_incidents_that_are_no_longer_open_are_ignored() -> None:
    actions = [_action("acknowledge", "2026-01-22 10:00:00")]

    assert build_triage_state(actions, {}) == {}


def test_episode_dates_compare_on_day_even_with_timestamps() -> None:
    actions = [_action("acknowledge", "2026-01-22 10:00:00", episode="2026-01-21T00:00:00")]

    assert build_triage_state(actions, EPISODES)[KEY] == TriageState(
        acknowledged=True,
        acknowledged_by="a@x.com",
        acknowledged_at="2026-01-22 10:00:00",
        last_action_at="2026-01-22 10:00:00",
    )


@pytest.mark.parametrize(
    ("action", "kwargs", "message"),
    [
        ("close", {}, "Unknown incident action"),
        ("assign", {"assignee": "  "}, "Enter an assignee"),
        ("note", {"note": ""}, "Enter a note"),
        ("note", {"note": "x" * 2001}, "at most 2000"),
    ],
)
def test_validate_action_rejects_bad_input(action, kwargs, message) -> None:
    with pytest.raises(ValueError, match=message):
        validate_action(action, **kwargs)
