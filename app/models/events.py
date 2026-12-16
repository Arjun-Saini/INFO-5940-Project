"""Deadline and calendar models."""

from __future__ import annotations

from datetime import date, datetime, time
from enum import StrEnum
from typing import Any, Literal, Self

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from app.models.courses import CourseId
from app.models.materials import Citation

AnchorSource = Literal["override", "term_start", "derived"]


class EventStatus(StrEnum):
    AWAITING_REVIEW = "awaiting_review"
    CONFIRMED = "confirmed"
    CONFLICT = "conflict"
    TBD = "tbd"
    REMOVED = "removed"  # taken off by the student; kept so it can be restored


Origin = Literal["syllabus", "student"]


class CandidateEvent(BaseModel):
    event_id: str = Field(max_length=100)
    document_id: str | None = Field(None, max_length=100)  # None for a deadline the student added
    course_id: CourseId
    assignment: str = Field(max_length=300)
    original_wording: str = Field(max_length=500)
    interpreted: AwareDatetime | date | None = None  # a date alone for all-day deadlines
    all_day: bool = False
    source_chunk_id: str | None = Field(None, max_length=100)  # None, too, for the student's own
    status: EventStatus = EventStatus.AWAITING_REVIEW
    # Where the week-one date came from. None if no anchor was used, or the student set the date.
    anchor_source: AnchorSource | None = None
    origin: Origin = "syllabus"
    note: str = Field("", max_length=300)  # the student's own words, e.g. "extension by email"

    @property
    def is_students(self) -> bool:
        return self.origin == "student"


class ExtractedItem(BaseModel):
    """One deadline as the model reported it, before any check."""

    assignment: str = Field(min_length=1, max_length=100)
    wording: str = Field(min_length=1, max_length=200)


class ParsedWording(BaseModel):
    """What a date wording says, before it is turned into a date (DT-1)."""

    kind: Literal["relative", "absolute", "tbd", "unknown"]
    week: int | None = None
    weekday: int | None = Field(None, ge=0, le=6)  # Monday is 0
    year: int | None = None  # only if written
    month: int | None = Field(None, ge=1, le=12)
    day: int | None = Field(None, ge=1, le=31)
    at: time | None = None


class ResolvedDate(BaseModel):
    value: AwareDatetime | date | None = None
    all_day: bool = False
    anchor_source: AnchorSource | None = None


class ReviewRow(BaseModel):
    """One row of the Deadline review (FR-DL-04)."""

    event: CandidateEvent
    source: Citation | None  # None for a deadline the student added
    needs_attention: bool
    conflicts_with: list[str] = Field(default_factory=list)  # event IDs


class EventEdit(BaseModel):
    """edit: set the date. confirm: accept it. pick: settle a conflict in favor of this event."""

    action: Literal["edit", "confirm", "pick"]
    # For edit: a date and time, or a date alone for an all-day deadline.
    interpreted: AwareDatetime | date | None = None

    @model_validator(mode="after")
    def _only_an_edit_has_a_date(self) -> Self:
        if (self.action == "edit") != (self.interpreted is not None):
            raise ValueError("a date goes with an edit, and only with an edit")
        return self


class EventAudit(BaseModel):
    """One change to an event's date, time or status (FR-DL-07)."""

    id: int
    event_id: str
    at: datetime
    before: dict[str, Any]
    after: dict[str, Any]


class AnchorOverride(BaseModel):
    """The student's own week-one date for a course (DEC-06)."""

    course_id: CourseId
    anchor: date


class IcsFile(BaseModel):
    filename: str = Field(max_length=200)
    content: bytes
    event_count: int = Field(ge=1)


class NothingToExport(BaseModel):
    reason: str = "You have no confirmed deadlines to export yet."
