"""Routing and chat models, shared by the router, the agents, the service and the UI."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.models.courses import CourseId, SectionId
from app.models.events import IcsFile
from app.models.materials import Citation
from app.models.planning import Interpretation, Schedule

MAX_MESSAGE_CHARS = 2000

SessionId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{1,64}$")]

Intent = Literal[
    "plan_schedule",
    "refine_schedule",
    "ask_course_info",
    "ask_deadline",
    "export_calendar",
    "out_of_scope",
]


class ChatInput(BaseModel):
    session_id: SessionId
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_MESSAGE_CHARS)
    ]


class RouteDetails(BaseModel):
    course_ids: list[CourseId] = Field(default_factory=list, max_length=30)
    section_ids: list[SectionId] = Field(default_factory=list, max_length=20)
    assignment: str | None = Field(None, max_length=60)
    # For ask_course_info: the course catalog, or the student's uploaded documents.
    scope: Literal["catalog", "materials"] = "materials"


class ClarifyOption(BaseModel):
    label: str = Field(max_length=200)
    section_id: SectionId | None = None
    assignment: str | None = Field(None, max_length=60)
    # The request to run when this option is chosen, instead of the original one (BR-28).
    request: str | None = Field(None, max_length=MAX_MESSAGE_CHARS)


class PendingClarification(BaseModel):
    """A question waiting for the student's answer, so a reply like 'the first one' resolves."""

    original_text: str = Field(max_length=MAX_MESSAGE_CHARS)
    intent: Intent
    details: RouteDetails
    options: list[ClarifyOption] = Field(min_length=2, max_length=10)
    # A yes-or-no question: a short yes picks the first option (BR-28).
    yes_no: bool = False


class RouteDecision(BaseModel):
    intent: Intent
    details: RouteDetails = Field(default_factory=RouteDetails)
    confidence: float = Field(ge=0, le=1)
    clarifying_question: str | None = None
    pending: PendingClarification | None = None
    # The request to act on. Differs from what was typed when it answers a clarifying question.
    message: str


class ChatResponse(BaseModel):
    trace_id: str
    intent: Intent
    reply: str
    clarifying_question: str | None = None
    interpretation: Interpretation | None = None
    schedules: list[Schedule] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    # True or False for answers about uploaded materials (False shows "could not verify").
    verified: bool | None = None
    calendar_file: IcsFile | None = None
    error: bool = False


class SessionSnapshot(BaseModel):
    """Session state as the UI shows it."""

    completed_courses: list[CourseId]
    reported_equivalents: list[str]
    interpretation: Interpretation | None
    candidates: list[Schedule]
    active_schedule: Schedule | None
