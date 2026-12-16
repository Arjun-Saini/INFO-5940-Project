"""Accounts as the UI sees them: never the password or its hash."""

from __future__ import annotations

from pydantic import BaseModel

from app.models.chat import SessionId


class Account(BaseModel):
    username: str
    session_id: SessionId
