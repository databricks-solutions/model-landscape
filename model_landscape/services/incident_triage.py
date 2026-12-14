"""Operator triage state for open incidents: acknowledgement, assignee, notes.

Incident rows are regenerated on every published refresh generation, so triage
lives in an append-only ``incident_actions`` log instead. Each action is tied to
an incident *episode*, identified by the ``window_end`` of the latest ``opened``
lifecycle event for that (model, feature, metric). ``window_end`` is a data date,
so it is stable across recomputes and bootstraps; when an incident recovers and
later reopens, the new episode starts with a clean triage state.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

ACTION_ACKNOWLEDGE = "acknowledge"
ACTION_UNACKNOWLEDGE = "unacknowledge"
ACTION_ASSIGN = "assign"
ACTION_UNASSIGN = "unassign"
ACTION_NOTE = "note"

VALID_ACTIONS = frozenset(
    {ACTION_ACKNOWLEDGE, ACTION_UNACKNOWLEDGE, ACTION_ASSIGN, ACTION_UNASSIGN, ACTION_NOTE}
)

MAX_NOTE_LENGTH = 2000
MAX_ASSIGNEE_LENGTH = 320

IncidentKey = tuple[str, str, str]


@dataclass(frozen=True)
class TriageState:
    acknowledged: bool = False
    acknowledged_by: str = ""
    acknowledged_at: str = ""
    assignee: str = ""
    last_note: str = ""
    last_note_by: str = ""
    last_action_at: str = ""


def _text(value: Any) -> str:
    if value is None:
        return ""
    try:
        import pandas as pd

        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value).strip()


def _date_text(value: Any) -> str:
    return _text(value)[:10]


def incident_key(row: dict[str, Any]) -> IncidentKey:
    return (
        _text(row.get("model_key")),
        _text(row.get("feature_name")),
        _text(row.get("metric_name")),
    )


def validate_action(action: str, *, assignee: str = "", note: str = "") -> None:
    if action not in VALID_ACTIONS:
        raise ValueError(f"Unknown incident action {action!r}.")
    if action == ACTION_ASSIGN and not assignee.strip():
        raise ValueError("Enter an assignee before assigning the incident.")
    if action == ACTION_NOTE and not note.strip():
        raise ValueError("Enter a note before saving it.")
    if len(assignee) > MAX_ASSIGNEE_LENGTH:
        raise ValueError(f"Assignee must be at most {MAX_ASSIGNEE_LENGTH} characters.")
    if len(note) > MAX_NOTE_LENGTH:
        raise ValueError(f"Note must be at most {MAX_NOTE_LENGTH} characters.")


def build_triage_state(
    actions: Iterable[dict[str, Any]],
    episodes: dict[IncidentKey, str],
) -> dict[IncidentKey, TriageState]:
    """Fold the action log into the current triage state per open incident.

    ``episodes`` maps each open incident key to its current episode
    ``window_end`` (ISO date). Actions for other episodes are ignored.
    """
    ordered = sorted(
        actions,
        key=lambda row: (_text(row.get("created_at")), _text(row.get("action_id"))),
    )
    state: dict[IncidentKey, dict[str, str | bool]] = {}
    for row in ordered:
        key = incident_key(row)
        episode = episodes.get(key)
        if episode is None or _date_text(row.get("episode_window_end")) != _date_text(episode):
            continue
        current = state.setdefault(key, {})
        action = _text(row.get("action"))
        actor = _text(row.get("actor"))
        created_at = _text(row.get("created_at"))
        if action == ACTION_ACKNOWLEDGE:
            current.update(acknowledged=True, acknowledged_by=actor, acknowledged_at=created_at)
        elif action == ACTION_UNACKNOWLEDGE:
            current.update(acknowledged=False, acknowledged_by="", acknowledged_at="")
        elif action == ACTION_ASSIGN:
            current["assignee"] = _text(row.get("assignee"))
        elif action == ACTION_UNASSIGN:
            current["assignee"] = ""
        elif action == ACTION_NOTE:
            current.update(last_note=_text(row.get("note")), last_note_by=actor)
        else:
            continue
        current["last_action_at"] = created_at
    return {key: TriageState(**values) for key, values in state.items()}
