"""check_requirements (T-3). CONTRACT: U2 implements `evaluate`."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.models.agent import AgentContext, ToolFailure, ToolInput
from app.models.courses import CourseId
from app.tools import ownership


class CheckRequirementsInput(ToolInput):
    proposed_courses: list[CourseId] = Field(
        default_factory=list, max_length=10, description="Courses the student might take."
    )


class CategoryProgress(BaseModel):
    category: str
    status: Literal["satisfied", "in_progress", "needs_confirmation"]
    counted_courses: list[str]
    remaining: str


class CheckRequirementsOutput(BaseModel):
    categories: list[CategoryProgress]


def evaluate(completed: list[str], proposed: list[str]) -> CheckRequirementsOutput:
    """Progress in each requirement category, with the proposed courses counted."""
    raise ToolFailure("unavailable", "Checking degree requirements isn't available yet.")


def check_requirements(args: CheckRequirementsInput, ctx: AgentContext) -> CheckRequirementsOutput:
    for course_id in args.proposed_courses:
        ownership.require_catalog_course(course_id)
    return evaluate(ctx.completed_courses, args.proposed_courses)
