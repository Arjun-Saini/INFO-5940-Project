"""Planning models shared by the planner agent, the solver and the checker."""

from __future__ import annotations

from datetime import time
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.courses import Course, CourseId, Day, Section, SectionId


class HardConstraints(BaseModel):
    no_days: list[Day] = Field(default_factory=list, max_length=7)
    earliest_start: time | None = None
    latest_end: time | None = None
    required_categories: list[str] = Field(default_factory=list, max_length=20)


class SoftPreferences(BaseModel):
    free_days: list[Day] = Field(default_factory=list, max_length=7)
    credit_target: float | None = Field(None, ge=1, le=30)
    low_workload: bool = False


class CreditRange(BaseModel):
    min: float = Field(ge=1, le=30)
    max: float = Field(ge=1, le=30)
    is_default: bool = False

    @model_validator(mode="after")
    def _ordered(self) -> CreditRange:
        if self.min > self.max:
            raise ValueError("The minimum credits must not exceed the maximum.")
        return self


class TopicCourse(BaseModel):
    course_id: CourseId
    title: str = Field(max_length=300)
    confidence: float = Field(ge=0, le=1)
    justification: str = Field("", max_length=500)
    uncertain: bool
    selected: bool


class TopicSet(BaseModel):
    """'2 ML electives': `count` courses from the selected ones."""

    tag: str = Field(max_length=30)
    count: int = Field(ge=1, le=6)
    courses: list[TopicCourse] = Field(default_factory=list, max_length=200)


class Interpretation(BaseModel):
    """How CoursePilot read a planning request. The student edits it before solving."""

    hard: HardConstraints = Field(default_factory=HardConstraints)
    soft: SoftPreferences = Field(default_factory=SoftPreferences)
    credit_range: CreditRange
    topic_sets: list[TopicSet] = Field(default_factory=list, max_length=10)
    inclusions: list[CourseId] = Field(default_factory=list, max_length=30)
    exclusions: list[CourseId] = Field(default_factory=list, max_length=30)
    unmatched_topics: list[str] = Field(default_factory=list, max_length=10)
    notes: list[str] = Field(default_factory=list, max_length=20)


RemovableConstraint = Literal[
    "no_days", "earliest_start", "latest_end", "free_days", "credit_target", "low_workload"
]


class ConstraintChanges(BaseModel):
    """One refinement. `remove` is applied before `add_hard` and `add_soft`."""

    replace_sections: list[SectionId] = Field(default_factory=list, max_length=20)
    add_hard: HardConstraints | None = None
    add_soft: SoftPreferences | None = None
    remove: list[RemovableConstraint] = Field(default_factory=list, max_length=6)
    pin: list[CourseId] = Field(default_factory=list, max_length=30)
    exclude: list[CourseId] = Field(default_factory=list, max_length=30)
    set_credit_range: CreditRange | None = None

    @model_validator(mode="after")
    def _not_both(self) -> ConstraintChanges:
        if both := set(self.pin) & set(self.exclude):
            raise ValueError(f"Cannot both pin and exclude {', '.join(sorted(both))}.")
        return self


class PrereqStatus(StrEnum):
    MET = "met"
    UNMET = "unmet"
    NEEDS_CONFIRMATION = "needs_confirmation"


class CheckPrereqsOutput(BaseModel):
    course_id: str
    status: PrereqStatus
    rule_text: str
    source_text: str
    reason: str


class CourseDetails(BaseModel):
    """A course's title, and its prerequisites as they apply to one student (US-04)."""

    course_id: CourseId
    title: str = Field(max_length=300)
    prereqs: CheckPrereqsOutput
    # The rule did not pass the trust gate, so it is shown as "not verified" (FR-UI-03).
    rule_uncertain: bool


class Condition(BaseModel):
    """A `needs_confirmation` course in a schedule, with what the student should check."""

    course_id: CourseId
    rule_text: str = Field("", max_length=3000)
    source_text: str = Field("", max_length=3000)
    reason: str = Field(max_length=1000)


class EnrollmentNote(BaseModel):
    """Who the catalog says can enroll, as written. Shown, never checked (DEC-34)."""

    course_id: CourseId
    text: str = Field(max_length=1000)


class Schedule(BaseModel):
    label: Literal["A", "B", "C"]
    sections: list[Section] = Field(max_length=40)
    credits: float = Field(ge=0, le=40)
    preferences_met: list[str] = Field(default_factory=list, max_length=20)
    conditions: list[Condition] = Field(default_factory=list, max_length=20)
    enrollment_notes: list[EnrollmentNote] = Field(default_factory=list, max_length=40)
    solver_chosen: list[CourseId] = Field(default_factory=list, max_length=20)

    @property
    def course_ids(self) -> list[str]:
        return list(dict.fromkeys(section.course_id for section in self.sections))


class SolveResult(BaseModel):
    kind: Literal["schedules", "infeasible", "timeout"]
    schedules: list[Schedule] = Field(default_factory=list, max_length=3)
    conflicts: list[str] = Field(default_factory=list, max_length=20)
    # What the separate checker found in schedules that were dropped, for the trace (FR-ELG-08).
    rejected: list[str] = Field(default_factory=list)


class SolveProblem(BaseModel):
    """Everything the solver and the separate checker need. Both get the same one."""

    interpretation: Interpretation
    courses: dict[CourseId, Course]  # the whole term
    prereqs: dict[CourseId, CheckPrereqsOutput]
    completed: list[CourseId] = Field(default_factory=list)
    # Only when changing a schedule: what it holds now, and which of those sections to swap out.
    current: list[SectionId] = Field(default_factory=list)
    replace: list[SectionId] = Field(default_factory=list)


class CheckReport(BaseModel):
    violations: list[str] = Field(default_factory=list)  # each starts with its rule, as "SCH-01: "

    @property
    def ok(self) -> bool:
        return not self.violations


class PlanResponse(BaseModel):
    """What the 'Find schedules', pin and exclude actions return to the UI."""

    trace_id: str
    reply: str
    result: SolveResult
    interpretation: Interpretation
