"""What tools and agents share.

This lives in `app.models`, not `app.agents`, because tools need it and must not import agents
(dependency rule R5).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.models.courses import CourseId
from app.models.planning import Interpretation, Schedule

ToolErrorKind = Literal[
    "invalid_args",  # the arguments did not validate
    "unknown_tool",  # not one of this agent's tools
    "missing_info",  # valid call, but something the tool needs is not known yet
    "no_match",  # a valid search that found nothing
    "forbidden",  # the ID belongs to another session or is not in the active schedule
    "unknown_id",  # no such course, section, document or event
    "unavailable",  # the tool is not built yet
    "failed",  # the tool broke
    "budget",  # the call limit was reached before this call
]


class ToolError(BaseModel):
    """A structured error the model can see and act on (FR-ELG-10, FR-AGT-02)."""

    kind: ToolErrorKind
    message: str


class ToolFailure(Exception):
    """Raised by a tool to return a ToolError."""

    def __init__(self, kind: ToolErrorKind, message: str, *, rejected: Sequence[str] = ()) -> None:
        super().__init__(message)
        # What the separate checker found, for the trace only (FR-ELG-08).
        self.rejected = list(rejected)
        self.error = ToolError(kind=kind, message=message)


class ToolInput(BaseModel):
    """Base for model-facing arguments. Keep fields flat: see app.agents.loop.tool_schema."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AgentContext(BaseModel):
    """Session data for tools, built from SessionState. The model never supplies it (AD-12)."""

    model_config = ConfigDict(frozen=True)

    session_id: str
    request: str = ""  # what the student asked, in their words
    active_course_ids: list[CourseId] = []
    completed_courses: list[CourseId] = []
    reported_equivalents: list[str] = []
    interpretation: Interpretation | None = None
    working_schedule: Schedule | None = None
