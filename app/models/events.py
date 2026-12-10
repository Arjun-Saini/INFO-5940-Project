"""Deadline and calendar models."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.models.courses import CourseId


class EventStatus(StrEnum):
    AWAITING_REVIEW = "awaiting_review"
    CONFIRMED = "confirmed"
    CONFLICT = "conflict"
    TBD = "tbd"


class CandidateEvent(BaseModel):
    event_id: str = Field(max_length=100)
    course_id: CourseId
    assignment: str = Field(max_length=300)
    original_wording: str = Field(max_length=500)
    interpreted: datetime | date | None = None
    all_day: bool = False
    source_chunk_id: str = Field(max_length=100)
    status: EventStatus = EventStatus.AWAITING_REVIEW
    anchor_source: str | None = Field(None, max_length=50)


class IcsFile(BaseModel):
    filename: str = Field(max_length=200)
    content: bytes
    event_count: int = Field(ge=1)


class NothingToExport(BaseModel):
    reason: str = "You have no confirmed deadlines to export yet."
