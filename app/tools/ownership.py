"""Checks on every ID that comes from the model or the UI (AD-12, rule R11).

Each function returns the record or raises ToolFailure.
"""

from __future__ import annotations

from app.db import courses_repo, documents_repo, events_repo
from app.models.agent import AgentContext, ToolFailure
from app.models.courses import Course, Section
from app.models.events import CandidateEvent
from app.models.materials import DocumentMeta


def require_catalog_course(course_id: str) -> Course:
    course = courses_repo.get_course(course_id)
    if course is None:
        raise ToolFailure("unknown_id", f"{course_id} is not in this term's catalog.")
    return course


def require_catalog_section(section_id: str) -> Section:
    course = require_catalog_course(section_id.rpartition("-")[0])
    for section in course.sections:
        if section.section_id == section_id:
            return section
    raise ToolFailure("unknown_id", f"{section_id} is not in this term's catalog.")


def require_active_course(ctx: AgentContext, course_id: str) -> str:
    if course_id not in ctx.active_course_ids:
        raise ToolFailure("forbidden", f"{course_id} is not in the schedule the student kept.")
    return course_id


def require_document(ctx: AgentContext, document_id: str) -> DocumentMeta:
    document = documents_repo.get(ctx.session_id, document_id)
    if document is None or document.course_id not in ctx.active_course_ids:
        raise ToolFailure("forbidden", "That document isn't available.")
    return document


def require_event(ctx: AgentContext, event_id: str) -> CandidateEvent:
    event = events_repo.get(ctx.session_id, event_id)
    if event is None or event.course_id not in ctx.active_course_ids:
        raise ToolFailure("forbidden", "That deadline isn't available.")
    return event
