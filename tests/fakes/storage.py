"""In-memory sessions and traces."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.db import sessions_repo, traces_repo


class Storage:
    def __init__(self) -> None:
        self.states: dict[str, str] = {}
        self.messages: list[tuple[str, str, str]] = []
        self.traces: list[dict[str, Any]] = []

    def load(self, session_id):
        return json.loads(self.states[session_id]) if session_id in self.states else None

    def save(self, session_id, state, messages):
        self.states[session_id] = json.dumps(state)
        self.messages += [(session_id, *message) for message in messages]

    def insert(self, **trace):
        json.dumps(trace["data"])  # must be storable
        self.traces.append(trace)

    def install(self, patch: pytest.MonkeyPatch) -> None:
        patch.setattr(sessions_repo, "load", self.load)
        patch.setattr(sessions_repo, "save", self.save)
        patch.setattr(traces_repo, "insert", self.insert)
