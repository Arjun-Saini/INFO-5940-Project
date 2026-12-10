"""Session builders."""

from __future__ import annotations

from app.models.planning import CreditRange, Interpretation
from app.state import SessionState
from tests.fakes.planning import canned, schedule

SESSION = "test-session"


def new() -> SessionState:
    return SessionState(session_id=SESSION)


def planned(**interpretation) -> SessionState:
    """Three proposed schedules, none kept."""
    state = new()
    state.interpretation = Interpretation(
        credit_range=CreditRange(min=12, max=18, is_default=True), **interpretation
    )
    state.candidates = canned()
    return state


def kept(*section_ids: str, **interpretation) -> SessionState:
    """A kept schedule: CS 4780 at 8:05, CS 4740 and CS 4820 unless told otherwise."""
    state = planned(**interpretation)
    state.active_schedule = schedule("A", *section_ids) if section_ids else state.candidates[0]
    return state
