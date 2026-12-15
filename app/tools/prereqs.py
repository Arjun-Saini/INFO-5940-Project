"""check_prereqs (T-2): whether a student meets a course's prerequisites (FR-ELG-01).

The answer is met, unmet or needs_confirmation. When the data is uncertain or incomplete it is
always needs_confirmation, never met (NFR-COR-02).
"""

from __future__ import annotations

from collections.abc import Iterable

from pydantic import Field

from app.db import courses_repo, derived_repo
from app.models.agent import AgentContext, ToolFailure, ToolInput
from app.models.courses import Course, CourseId, find_course_ids
from app.models.derived import PrereqRecord, PrereqRule, RecordStatus
from app.models.planning import CheckPrereqsOutput as CheckPrereqsOutput
from app.models.planning import CourseDetails
from app.models.planning import PrereqStatus as PrereqStatus
from app.tools import ownership

MET, UNMET, CONFIRM = PrereqStatus.MET, PrereqStatus.UNMET, PrereqStatus.NEEDS_CONFIRMATION


class CheckPrereqsInput(ToolInput):
    """Completed courses are not an argument: they come from the context (AD-12)."""

    course_id: CourseId = Field(description="For example 'CS 4780'.")


def rule_text(rule: PrereqRule | None) -> str:
    """For example '(CS 2110 or equivalent) and MATH 1920'."""
    if rule is None:
        return ""
    if rule.course:
        return f"{rule.course} or equivalent" if rule.op == "course_or_equiv" else rule.course
    parts = [
        f"({rule_text(c)})" if c.children or c.op == "course_or_equiv" else rule_text(c)
        for c in rule.children
    ]
    return f" {rule.op} ".join(parts)


def _shown_rule(record: PrereqRecord) -> str:
    """An uncertain rule can be wrong, so it must not read like the catalog's own words."""
    text = rule_text(record.rule)
    return f"unverified: {text}" if text and record.status is RecordStatus.UNCERTAIN else text


def _twins(courses: Iterable[Course]) -> dict[str, set[str]]:
    """Cross-listed courses. Two courses are cross-listed if either one lists the other."""
    twins: dict[str, set[str]] = {}
    for course in courses:
        for other in course.cross_listings:
            if other != course.course_id:
                twins.setdefault(course.course_id, set()).add(other)
                twins.setdefault(other, set()).add(course.course_id)
    return twins


class _Student:
    """What one student has taken, with the catalog's cross-listings."""

    def __init__(
        self, completed: list[str], equivalents: list[str], twins: dict[str, set[str]]
    ) -> None:
        self.completed = set(completed)
        # Free text, so it counts for every course code it mentions and is never verified.
        self.reported = {c for entry in equivalents for c in find_course_ids(entry)}
        self.twins = twins

    def evaluate(self, rule: PrereqRule) -> tuple[PrereqStatus, list[str]]:
        """The status, and the facts behind it."""
        if rule.course:
            return self._course(rule.course, rule.op == "course_or_equiv")

        results = [self.evaluate(child) for child in rule.children]
        statuses = {status for status, _ in results}
        # Best to worst for "or", worst to best for "and": the first one present decides.
        order = (MET, CONFIRM, UNMET) if rule.op == "or" else (UNMET, CONFIRM, MET)
        status = next(s for s in order if s in statuses)
        # "or" needs only the part that decided it. "and" needs every part.
        reasons = [
            reason
            for part, facts in results
            if rule.op == "and" or part is status
            for reason in facts
        ]
        return status, list(dict.fromkeys(reasons))

    def _course(self, course_id: str, equivalent_allowed: bool) -> tuple[PrereqStatus, list[str]]:
        if course_id in self.completed:
            return MET, [f"{course_id} completed"]
        if taken := sorted(self.completed & self.twins.get(course_id, set())):  # DEC-39
            return CONFIRM, [f"{taken[0]} completed, which is cross-listed with {course_id}"]
        if equivalent_allowed and course_id in self.reported:  # DEC-07
            return CONFIRM, [f"unverified equivalent to {course_id}"]
        return UNMET, [f"{course_id} not completed"]


def _record(course_id: str, records: dict[str, PrereqRecord]) -> PrereqRecord:
    missing = RecordStatus.MISSING
    return records.get(course_id) or PrereqRecord(course_id=course_id, status=missing)


def _shown_record(
    course_id: str, records: dict[str, PrereqRecord], twins: dict[str, set[str]]
) -> PrereqRecord:
    """The record behind the answer: the course's own, or if that lists no prerequisites, the one
    of a cross-listed course that does (DEC-37)."""
    own = _record(course_id, records)
    if own.status is RecordStatus.NONE:
        for twin in sorted(twins.get(course_id, ())):
            if _record(twin, records).status in (RecordStatus.TRUSTED, RecordStatus.UNCERTAIN):
                return records[twin]
    return own


def _result(
    course_id: str, records: dict[str, PrereqRecord], student: _Student
) -> CheckPrereqsOutput:
    record = _record(course_id, records)
    shown = _shown_record(course_id, records, student.twins)
    match record.status:
        case RecordStatus.NONE:
            status, reason = MET, "no prerequisites listed"
            if shown is not record:  # DEC-37
                status = CONFIRM
                reason = (
                    f"{course_id} lists no prerequisites, but it is cross-listed with "
                    f"{shown.course_id}, which does"
                )
        case RecordStatus.TRUSTED if record.rule:
            status, facts = student.evaluate(record.rule)
            reason = "; ".join(facts)
        case RecordStatus.UNCERTAIN:
            status, reason = CONFIRM, "; ".join(record.failed_checks)
        case _:
            status, reason = CONFIRM, "prerequisite data not provided by the catalog"
    return CheckPrereqsOutput(
        course_id=course_id,
        status=status,
        rule_text=_shown_rule(shown),
        source_text=shown.source_text,
        reason=reason,
    )


def evaluate_all(
    courses: list[Course], completed: list[str], equivalents: list[str]
) -> dict[str, CheckPrereqsOutput]:
    """Every course of the term at once, with one database read."""
    records = derived_repo.get_prereqs(c.course_id for c in courses)
    student = _Student(completed, equivalents, _twins(courses))
    return {c.course_id: _result(c.course_id, records, student) for c in courses}


def evaluate(course: Course, completed: list[str], equivalents: list[str]) -> CheckPrereqsOutput:
    """One course. It needs the whole catalog, because either twin may list the other."""
    others = [c for c in courses_repo.all_courses() if c.course_id != course.course_id]
    return evaluate_all([course, *others], completed, equivalents)[course.course_id]


def details(
    course_ids: list[str], completed: list[str], equivalents: list[str]
) -> list[CourseDetails]:
    """What the UI shows about some of the term's courses (US-04)."""
    catalog = {c.course_id: c for c in courses_repo.all_courses()}
    if unknown := next((c for c in course_ids if c not in catalog), None):
        raise ToolFailure("unknown_id", f"{unknown} is not in this term's catalog.")
    records = derived_repo.get_prereqs(catalog)
    student = _Student(completed, equivalents, _twins(catalog.values()))
    return [
        CourseDetails(
            course_id=c,
            title=catalog[c].title,
            prereqs=_result(c, records, student),
            rule_uncertain=_shown_record(c, records, student.twins).status
            is RecordStatus.UNCERTAIN,
        )
        for c in dict.fromkeys(course_ids)
    ]


def check_prereqs(args: CheckPrereqsInput, ctx: AgentContext) -> CheckPrereqsOutput:
    course = ownership.require_catalog_course(args.course_id)
    return evaluate(course, ctx.completed_courses, ctx.reported_equivalents)
