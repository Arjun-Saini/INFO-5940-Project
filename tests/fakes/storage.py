"""In-memory sessions and traces."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.db import accounts_repo, sessions_repo, traces_repo


class Storage:
    def __init__(self) -> None:
        self.states: dict[str, str] = {}
        self.messages: list[tuple[str, str, str]] = []
        self.traces: list[dict[str, Any]] = []
        self.accounts: dict[str, dict[str, str]] = {}

    def load(self, session_id):
        return json.loads(self.states[session_id]) if session_id in self.states else None

    def save(self, session_id, state, messages):
        self.states[session_id] = json.dumps(state)
        self.messages += [(session_id, *message) for message in messages]

    def insert(self, **trace):
        json.dumps(trace["data"])  # must be storable
        self.traces.append(trace)

    def recent(self, session_id, limit):
        rows = [
            {**t, "created_at": t["data"]["started_at"]}
            for t in self.traces
            if session_id is None or t["session_id"] == session_id
        ]
        return sorted(rows, key=lambda r: r["created_at"], reverse=True)[:limit]

    def create(self, username, password_hash, session_id):
        if username in self.accounts:
            return False
        self.accounts[username] = {
            "username": username, "password_hash": password_hash, "session_id": session_id
        }  # fmt: skip
        return True

    def find(self, username):
        return self.accounts.get(username)

    def owner(self, session_id):
        found = [a for a in self.accounts.values() if a["session_id"] == session_id]
        return found[0]["username"] if found else None

    def install(self, patch: pytest.MonkeyPatch) -> None:
        patch.setattr(accounts_repo, "owner", self.owner)
        patch.setattr(accounts_repo, "create", self.create)
        patch.setattr(accounts_repo, "find", self.find)
        patch.setattr(sessions_repo, "load", self.load)
        patch.setattr(sessions_repo, "save", self.save)
        patch.setattr(traces_repo, "insert", self.insert)
        patch.setattr(traces_repo, "recent", self.recent)
