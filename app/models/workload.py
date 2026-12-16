"""The week ahead: how heavy it is, and what to start first."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.models.courses import CourseId

Kind = Literal["exam", "project", "homework", "quiz", "other"]
Level = Literal["none", "light", "normal", "heavy"]


class WeekItem(BaseModel):
    event_id: str
    course_id: CourseId
    assignment: str
    kind: Kind
    due: date
    due_text: str  # e.g. "Thu, Oct 29, 11:59 PM" or "Fri, Oct 2, all day"
    start_by: date  # when to begin, so that there is time for it
    confirmed: bool  # False: the date still needs checking in Deadline review


class WeekLoad(BaseModel):
    level: Level
    start: date
    end: date
    items: list[WeekItem] = Field(default_factory=list)  # in the order to work on them
    exams: list[WeekItem] = Field(default_factory=list)
    weight: int = 0
    undated: int = 0  # deadlines of these courses with no date yet
    unconfirmed: int = 0
