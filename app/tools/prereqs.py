"""check_prereqs (T-2). CONTRACT: U2 implements `evaluate`."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

from app.models.agent import AgentContext, ToolFailure, ToolInput
from app.models.courses import Course, CourseId
from app.tools import ownership


class PrereqStatus(StrEnum):
    MET = "met"
    UNMET = "unmet"
    NEEDS_CONFIRMATION = "needs_confirmation"


class CheckPrereqsInput(ToolInput):
    """Completed courses are not an argument: they come from the context (AD-12)."""

    course_id: CourseId = Field(description="For example 'CS 4780'.")


class CheckPrereqsOutput(BaseModel):
    course_id: str
    status: PrereqStatus
    rule_text: str
    source_text: str
    reason: str


def evaluate(course: Course, completed: list[str], equivalents: list[str]) -> CheckPrereqsOutput:
    """Three-valued prerequisite check (technical-environment.md section 6.2)."""
    raise ToolFailure("unavailable", "Checking prerequisites isn't available yet.")


def check_prereqs(args: CheckPrereqsInput, ctx: AgentContext) -> CheckPrereqsOutput:
    course = ownership.require_catalog_course(args.course_id)
    return evaluate(course, ctx.completed_courses, ctx.reported_equivalents)
