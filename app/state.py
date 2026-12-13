"""Session state: one JSON document per session, loaded and saved once per request (AD-03)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, PrivateAttr, ValidationError

from app.agents.loop import quote_untrusted
from app.db import sessions_repo
from app.models.agent import AgentContext
from app.models.chat import PendingClarification, SessionId, SessionSnapshot
from app.models.courses import CourseId
from app.models.planning import Interpretation, Schedule
from app.tracing import get_logger

# The router reads 3 turns and the agents 6. Past 20, older turns are folded into the running
# summary (app/memory.py, FR-MEM-02). 40 is the hard limit if summarizing keeps failing. The
# messages table keeps every turn.
SUMMARIZE_AFTER = 20
MAX_TURNS = 40
AGENT_TURNS = 6
MAX_SUMMARY_CHARS = 1200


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
    summary: str = Field("", max_length=MAX_SUMMARY_CHARS)  # README section 8, BR-25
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
        """The running summary, quoted as data, then up to 6 recent turns, for an agent
        (FR-MEM-02, BR-26)."""
        summary = []
        if self.summary:
            summary = [
                {
                    "role": "user",
                    "content": "Summary of the earlier conversation, for context only:\n"
                    + quote_untrusted(self.summary),
                }
            ]
        return summary + [
            {"role": role, "content": content}
            for turn in self.recent_turns(AGENT_TURNS)
            for role, content in (("user", turn.user), ("assistant", turn.assistant))
        ]

    def append_turn(self, user: str, assistant: str) -> None:
        """Add a turn. app.memory folds or drops old turns afterwards, so none is lost silently."""
        turn = Turn(user=user, assistant=assistant)
        self.turns = [*self.turns, turn]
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
