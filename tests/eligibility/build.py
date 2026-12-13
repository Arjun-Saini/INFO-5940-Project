"""Short ways to write courses, requests and whole terms in tests."""

from __future__ import annotations

from datetime import time

from app.db import courses_repo, derived_repo
from app.models.agent import AgentContext
from app.models.courses import Course, Meeting, Section
from app.models.derived import PrereqRecord, PrereqRule, RecordStatus
from app.models.planning import (
    ConstraintChanges,
    CreditRange,
    HardConstraints,
    Interpretation,
    Schedule,
    SoftPreferences,
    TopicCourse,
    TopicSet,
)
from app.tools import planning


def section(section_id: str, when: str = "", component="LEC", group=1, **dates) -> Section:
    """`when` is like 'Mon/Wed 9-10', or empty for no set time."""
    meetings = []
    if when:
        days, hours = when.split()
        start, end = hours.split("-")
        meetings = [Meeting(days=days.split("/"), start=time(int(start)), end=time(int(end)))]
    return Section(
        section_id=section_id, course_id=section_id[:-4], component=component,
        enroll_group=group, meetings=meetings, **dates,
    )  # fmt: skip


def course(course_id: str, *when: str, credits: float = 4, **fields) -> Course:
    """One lecture for each time given, or the `sections` given."""
    fields.setdefault(
        "sections", [section(f"{course_id}-{i:03d}", w) for i, w in enumerate(when, 1)]
    )
    fields.setdefault("credits_max", credits)
    return Course(course_id=course_id, title=course_id, credits_min=credits, **fields)


def trusted(course_id: str, rule: PrereqRule, text: str = "the catalog's words") -> PrereqRecord:
    return PrereqRecord(
        course_id=course_id, status=RecordStatus.TRUSTED, rule=rule, source_text=text,
        model_score=0.9,
    )  # fmt: skip


def uncertain(course_id: str, text: str = "Ask the instructor") -> PrereqRecord:
    return PrereqRecord(
        course_id=course_id, status=RecordStatus.UNCERTAIN, source_text=text,
        failed_checks=["wording not expressible: 'instructor'"],
    )  # fmt: skip


def needs(course_id: str, *others: str) -> PrereqRecord:
    """A trusted rule that asks for every one of these courses."""
    leaves = [PrereqRule(op="course", course=c) for c in others]
    rule = leaves[0] if len(leaves) == 1 else PrereqRule(op="and", children=leaves)
    return trusted(course_id, rule, " and ".join(others))


def topic(tag: str, count: int, *courses: str, unselected=()) -> TopicSet:
    return TopicSet(
        tag=tag,
        count=count,
        courses=[
            TopicCourse(
                course_id=c, title=c, confidence=0.9, uncertain=False, selected=c not in unselected
            )
            for c in (*courses, *unselected)
        ],
    )


def request(low=4, high=18, *, named=(), excluded=(), topics=(), target=None, free=(), **hard):
    return Interpretation(
        hard=HardConstraints(**hard),
        soft=SoftPreferences(free_days=list(free), credit_target=target),
        credit_range=CreditRange(min=low, max=high),
        topic_sets=list(topics),
        inclusions=list(named),
        exclusions=list(excluded),
    )


class Term:
    """A catalog behind the repositories. A course with no record lists no prerequisites."""

    def __init__(self, patch, *courses: Course, records: list[PrereqRecord] | None = None) -> None:
        self.courses = {c.course_id: c for c in courses}
        self.records = {
            c: PrereqRecord(course_id=c, status=RecordStatus.NONE) for c in self.courses
        } | {r.course_id: r for r in records or []}
        patch.setattr(courses_repo, "all_courses", lambda: list(courses))
        patch.setattr(courses_repo, "get_course", self.courses.get)
        patch.setattr(derived_repo, "get_prereqs", lambda ids: {c: self.records[c] for c in ids})

    def schedule(self, *section_ids: str, chosen=()) -> Schedule:
        sections = [
            next(s for s in self.courses[i[:-4]].sections if s.section_id == i)
            for i in section_ids
        ]  # fmt: skip
        credits = sum(self.courses[c].credits_min for c in {s.course_id for s in sections})
        return Schedule(label="A", sections=sections, credits=credits, solver_chosen=list(chosen))

    def solve(self, asked: Interpretation, *, completed=(), working=None, equivalents=(), **change):
        return planning.solve_with_checks(
            asked,
            ConstraintChanges(**change),
            AgentContext(
                session_id="t",
                completed_courses=list(completed),
                reported_equivalents=list(equivalents),
                working_schedule=working,
            ),
        )

    def problem(self, asked: Interpretation, *, completed=(), working=None, **change):
        return planning._problem(
            asked,
            ConstraintChanges(**change),
            AgentContext(
                session_id="t", completed_courses=list(completed), working_schedule=working
            ),
        )
