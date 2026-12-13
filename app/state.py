"""Session state: one JSON document per session, loaded and saved once per request (AD-03)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, PrivateAttr, ValidationError

from app.db import sessions_repo
from app.models.agent import AgentContext
from app.models.chat import PendingClarification, SessionId, SessionSnapshot
from app.models.courses import CourseId
from app.models.planning import Interpretation, Schedule
from app.tracing import get_logger

# Enough for the router (3 turns) and the agents (6). The messages table keeps the rest.
MAX_TURNS = 20
AGENT_TURNS = 6


class Turn(BaseModel):
    user: str
    assistant: str


class SessionState(BaseModel):
    schema_version: Literal[1] = 1
    session_id: SessionId
    completed_courses: list[CourseId] = Field(default_factory=list, max_length=100)
    reported_equivalents: list[str] = Field(default_factory=list, max_length=30)
    interpretation: Interpretation | None = None
    candidates: list[Schedule] = Field(default_factory=list, max_length=3)
    active_schedule: Schedule | None = None
    current_course: CourseId | None = None
    current_assignment: str | None = None
    pending: PendingClarification | None = None
    summary: str = ""  # README section 8: filled once the summarizer exists
    turns: list[Turn] = Field(default_factory=list)
    _unsaved: list[Turn] = PrivateAttr(default_factory=list)

    @property
    def active_course_ids(self) -> list[str]:
        return self.active_schedule.course_ids if self.active_schedule else []

    @property
    def has_schedules(self) -> bool:
        return bool(self.active_schedule or self.candidates)

    def recent_turns(self, count: int) -> list[Turn]:
        return self.turns[-count:]

    def conversation(self) -> list[dict[str, str]]:
        """Recent turns as model messages, for an agent (FR-MEM-02)."""
        return [
            {"role": role, "content": content}
            for turn in self.recent_turns(AGENT_TURNS)
            for role, content in (("user", turn.user), ("assistant", turn.assistant))
        ]

    def append_turn(self, user: str, assistant: str) -> None:
        turn = Turn(user=user, assistant=assistant)
        self.turns = [*self.turns, turn][-MAX_TURNS:]
        self._unsaved.append(turn)

    def context(self, request: str = "", working_schedule: Schedule | None = None) -> AgentContext:
        """What tools may know about this session. A change is made to the schedule given, else the
        kept one, else schedule A (BR-22)."""
        first = self.candidates[0] if self.candidates else None
        return AgentContext(
            session_id=self.session_id,
            request=request,
            active_course_ids=self.active_course_ids,
            completed_courses=self.completed_courses,
            reported_equivalents=self.reported_equivalents,
            interpretation=self.interpretation,
            working_schedule=working_schedule or self.active_schedule or first,
        )

    def snapshot(self) -> SessionSnapshot:
        return SessionSnapshot.model_validate(
            self.model_dump(include=set(SessionSnapshot.model_fields))
        )


def load_state(session_id: str) -> SessionState:
    """The saved state, or a new one. State from an incompatible version starts over."""
    stored = sessions_repo.load(session_id)
    if stored is not None:
        try:
            return SessionState.model_validate(stored)
        except ValidationError:
            get_logger("state").warning("discarded session state that no longer validates")
    return SessionState(session_id=session_id)


def save_state(state: SessionState) -> None:
    messages = [
        message
        for turn in state._unsaved
        for message in (("user", turn.user), ("assistant", turn.assistant))
    ]
    sessions_repo.save(state.session_id, state.model_dump(mode="json"), messages)
    state._unsaved.clear()
