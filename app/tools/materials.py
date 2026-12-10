"""search_materials (T-5). CONTRACT: U4 implements `retrieve`."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.agent import AgentContext, ToolFailure, ToolInput
from app.models.courses import CourseId
from app.models.materials import Passage
from app.tools import ownership


class SearchMaterialsInput(ToolInput):
    queries: list[str] = Field(min_length=1, max_length=5, description="One to five searches.")
    course_ids: list[CourseId] = Field(
        default_factory=list, max_length=10, description="Leave empty to search every course."
    )
    document_ids: list[str] = Field(default_factory=list, max_length=10)


class SearchMaterialsOutput(BaseModel):
    passages: list[Passage] = Field(max_length=5)


def retrieve(
    queries: list[str], course_ids: list[str], document_ids: list[str], session_id: str
) -> SearchMaterialsOutput:
    """Hybrid search (README section 4): the top five passages, best first."""
    raise ToolFailure("unavailable", "Searching your course materials isn't available yet.")


def search_materials(args: SearchMaterialsInput, ctx: AgentContext) -> SearchMaterialsOutput:
    for course_id in args.course_ids:
        ownership.require_active_course(ctx, course_id)
    for document_id in args.document_ids:
        ownership.require_document(ctx, document_id)
    courses = args.course_ids or ctx.active_course_ids
    output = retrieve(args.queries, courses, args.document_ids, ctx.session_id)
    if not output.passages:
        raise ToolFailure("no_match", "Nothing in the uploaded materials matches.")
    return output
