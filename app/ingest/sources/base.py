"""What every catalog source returns. Another institution needs only a new module next to this."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from pydantic import BaseModel, Field

from app.models.courses import CourseId, Section


class SourceError(Exception):
    """The catalog could not be fetched, or too much of it was invalid to use."""


class CatalogCourse(BaseModel):
    """Public catalog facts only. It has no field for instructors, so none can be saved (DEC-31)."""

    course_id: CourseId
    title: str = Field(min_length=1, max_length=300)
    description: str = Field("", max_length=5000)
    cross_listings: list[CourseId] = Field(default_factory=list, max_length=20)
    credits_min: float = Field(ge=0, le=30)
    credits_max: float = Field(ge=0, le=30)
    # None: the source did not return the field (DEC-19). Joined, these fit Course.prereq_text.
    prereq_text: str | None = Field(None, max_length=2400)
    coreq_text: str | None = Field(None, max_length=500)
    enrollment_note: str = Field("", max_length=1000)
    forbidden_overlaps: list[CourseId] = Field(default_factory=list, max_length=30)
    sections: list[Section] = Field(min_length=1, max_length=200)


class SkippedCourse(BaseModel):
    course: str = Field(max_length=30)
    reason: str = Field(max_length=500)


class CatalogExport(BaseModel):
    term: str = Field(max_length=10)
    source: str = Field(max_length=200)
    fetched_at: datetime
    courses: list[CatalogCourse] = Field(min_length=1, max_length=5000)
    skipped: list[SkippedCourse] = Field(default_factory=list, max_length=5000)


class CourseSource(Protocol):
    def fetch(self, term: str, subjects: list[str]) -> CatalogExport:
        """Raises SourceError."""
        ...
