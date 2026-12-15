"""Course catalog models."""

from __future__ import annotations

import re
from datetime import date, time
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints

DAYS: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_DAY_ALIASES = {
    "m": "Mon", "t": "Tue", "w": "Wed", "r": "Thu", "th": "Thu", "f": "Fri", "s": "Sat", "u": "Sun",
}  # fmt: skip


def normalize_day(value: object) -> object:
    """Accept 'Friday', 'fridays', 'F' or 'Fri'. Anything else is left for Pydantic to reject."""
    if not isinstance(value, str):
        return value
    text = value.strip().lower()
    if text in _DAY_ALIASES:
        return _DAY_ALIASES[text]
    return next((day for day in DAYS if len(text) >= 3 and text.startswith(day.lower())), value)


def normalize_course_id(value: object) -> object:
    """'cs4780' and 'CS-4780' become 'CS 4780'."""
    if not isinstance(value, str):
        return value
    match = re.fullmatch(r"\s*([A-Za-z]{2,6})[\s-]*(\d{4})\s*", value)
    return f"{match[1].upper()} {match[2]}" if match else value


# Words that come before a year or a number in ordinary writing, so "fall 2026" is not a course.
_NOT_SUBJECTS = frozenset(
    "fall spring summer winter in by of on the for since until after before and or at to from "
    "year class course january february march april may june july august september october "
    "november december".split()
)


def find_course_ids(text: str) -> list[str]:
    """Course codes mentioned in free text, normalized, in order, without repeats."""
    found = re.findall(r"\b([A-Za-z]{2,6})[ -]?(\d{4})\b", text)
    ids = (f"{subj.upper()} {num}" for subj, num in found if subj.lower() not in _NOT_SUBJECTS)
    return list(dict.fromkeys(ids))


Day = Annotated[
    Literal["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], BeforeValidator(normalize_day)
]
CourseId = Annotated[
    str, BeforeValidator(normalize_course_id), StringConstraints(pattern=r"^[A-Z]{2,6} \d{4}$")
]
SectionId = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2,6} \d{4}-[A-Z0-9]{2,6}$")]


def format_time(value: time) -> str:
    return f"{value.hour % 12 or 12}:{value.minute:02d} {'AM' if value.hour < 12 else 'PM'}"


class Meeting(BaseModel):
    days: list[Day] = Field(min_length=1, max_length=7)
    start: time
    end: time


class Section(BaseModel):
    section_id: SectionId
    course_id: CourseId
    component: str = Field(max_length=10)  # LEC, DIS, LAB, ...
    # A student takes all of a course's components from one enrollment group.
    enroll_group: int = Field(1, ge=1)
    meetings: list[Meeting] = Field(default_factory=list, max_length=20)
    start_date: date | None = None
    end_date: date | None = None

    def describe(self) -> str:
        """For example 'CS 4780-001 LEC Tue/Thu 8:05 AM-9:20 AM'."""
        times = ", ".join(
            f"{'/'.join(m.days)} {format_time(m.start)}-{format_time(m.end)}" for m in self.meetings
        )
        return f"{self.section_id} {self.component} {times or 'no set time'}"


class TopicTag(BaseModel):
    tag: str = Field(max_length=30)
    confidence: float = Field(ge=0, le=1)
    justification: str = Field("", max_length=500)
    uncertain: bool


class Course(BaseModel):
    course_id: CourseId
    title: str = Field(max_length=300)
    description: str = Field("", max_length=5000)
    cross_listings: list[CourseId] = Field(default_factory=list, max_length=20)
    credits_min: float = Field(ge=0, le=30)
    credits_max: float = Field(ge=0, le=30)
    # None: the catalog did not return the field. "": it returned an empty one (DEC-19).
    prereq_text: str | None = Field(None, max_length=3000)
    # Who the catalog says can enroll, as written. Shown to the student, never checked (DEC-34).
    enrollment_note: str = Field("", max_length=1000)
    # Courses that cannot count for credit together with this one (DEC-35).
    forbidden_overlaps: list[CourseId] = Field(default_factory=list, max_length=30)
    sections: list[Section] = Field(default_factory=list, max_length=200)
    topic_tags: list[TopicTag] = Field(default_factory=list, max_length=30)


class CourseChoice(BaseModel):
    """One entry of the completed-courses list."""

    course_id: CourseId
    # None for a course that only a prerequisite rule mentions: the catalog has no entry for it.
    title: str | None = Field(None, max_length=300)


class CourseCatalog(BaseModel):
    """The configured term and the courses a student can mark as completed (FR-PLN-07)."""

    term: str = Field(max_length=10)
    courses: list[CourseChoice]
