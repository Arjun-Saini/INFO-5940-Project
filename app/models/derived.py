"""Records that ingestion derives from the catalog, with the evidence behind them."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.courses import CourseId

MAX_RULE_DEPTH = 6
MAX_RULE_COURSES = 40


class PrereqRule(BaseModel):
    """A prerequisite expression. `course_or_equiv` preserves an "or equivalent" branch."""

    op: Literal["course", "course_or_equiv", "and", "or"]
    course: CourseId | None = None
    children: list[PrereqRule] = Field(default_factory=list, max_length=MAX_RULE_COURSES)

    def courses(self) -> Iterator[str]:
        if self.course:
            yield self.course
        for child in self.children:
            yield from child.courses()

    def depth(self) -> int:
        return 1 + max((child.depth() for child in self.children), default=0)

    @model_validator(mode="after")
    def _well_formed(self) -> PrereqRule:
        if self.op in ("and", "or"):
            if self.course or len(self.children) < 2:
                raise ValueError(f"'{self.op}' needs at least two children and no course.")
        elif not self.course or self.children:
            raise ValueError(f"'{self.op}' needs a course and no children.")
        if self.depth() > MAX_RULE_DEPTH:
            raise ValueError(f"A rule can be at most {MAX_RULE_DEPTH} levels deep.")
        if sum(1 for _ in self.courses()) > MAX_RULE_COURSES:
            raise ValueError(f"A rule can hold at most {MAX_RULE_COURSES} courses.")
        return self


class RecordStatus(StrEnum):
    """What ingestion knows about a course's prerequisites. Not a student's eligibility."""

    NONE = "none"  # the catalog says there are none
    TRUSTED = "trusted"  # the rule passed every check in the trust gate
    UNCERTAIN = "uncertain"  # it failed at least one
    MISSING = "missing"  # the catalog did not provide the field


class PrereqRecord(BaseModel):
    """The database enforces the same status rules (migration 0002)."""

    course_id: CourseId
    status: RecordStatus
    rule: PrereqRule | None = None
    source_text: str = Field("", max_length=3000)
    model_score: float | None = Field(None, ge=0, le=1)
    failed_checks: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def _status_matches_evidence(self) -> PrereqRecord:
        if self.status is RecordStatus.TRUSTED:
            if self.rule is None or self.model_score is None or self.failed_checks:
                raise ValueError("A trusted record needs a rule, a score and no failed checks.")
        elif self.status is RecordStatus.UNCERTAIN:
            if not self.failed_checks:
                raise ValueError("An uncertain record must name a failed check.")
        elif self.rule is not None or self.failed_checks:
            raise ValueError(f"A record with status '{self.status}' has no rule or checks.")
        return self


class DerivedRecordEnvelope[T: BaseModel](BaseModel):
    """One cached model output, with what is needed to tell whether it is still current."""

    input_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    model: str = Field(max_length=100)
    prompt_version: str = Field(max_length=50)
    created_at: datetime
    payload: T


class TermInfo(BaseModel):
    """The loaded term and the date its Week 1 is counted from (DEC-06)."""

    term: str = Field(max_length=10)
    anchor: date
    anchor_source: Literal["derived", "override"]
