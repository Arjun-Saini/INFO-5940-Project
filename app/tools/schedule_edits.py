"""Adding and removing courses in the kept schedule (FR-SEL-04, U3 BR-30 to BR-35).

Every edit is checked by the separate checker (CK-1), unchanged. What it finds is sorted by rule:
some refuse the edit, some are allowed with a warning, and the request's own rules are shown as no
longer met. No model is called.
"""

from __future__ import annotations

from itertools import combinations, product

from app.db import courses_repo
from app.models.courses import Course, CourseId, Section
from app.models.planning import (
    Condition,
    EnrollmentNote,
    Interpretation,
    PrereqStatus,
    Schedule,
    ScheduleEdit,
    SectionGroup,
    SolveProblem,
)
from app.tools import checker, prereqs

LAST_COURSE = "Keep at least one course. To start over, plan again."
REFUSE = ("SCH-01", "SCH-02")  # can't be true of a real timetable
WARN = ("SCH-05", "SCH-08", "SCH-09")  # an instructor or adviser can allow these
UNMET = ("SCH-03", "SCH-04", "SCH-06", "SCH-07")  # the request's own rules
# SCH-10 to SCH-12 describe how the solver fills a schedule, so they don't apply (BR-30).


def problem(
    interpretation: Interpretation, completed: list[CourseId], equivalents: list[str]
) -> SolveProblem:
    """What the checker needs, built as planning builds it for a solve, with no sections to keep or
    swap: an edit is judged on what the schedule contains."""
    courses = courses_repo.all_courses()
    return SolveProblem(
        interpretation=interpretation,
        courses={c.course_id: c for c in courses},
        prereqs=prereqs.evaluate_all(courses, completed, equivalents),
        completed=completed,
    )


MAX_OPTIONS = 60  # section choices listed for one course


def groups(course: Course, kept: Schedule) -> list[SectionGroup]:
    """Every way to take the course: one section of each component, all from one enrollment group
    (SCH-02). Ordered by group, then by section number, each with the kept courses it clashes
    with. The course's own sections in the schedule are left out, so they can be switched."""
    others = [s for s in kept.sections if s.course_id != course.course_id]
    found: list[SectionGroup] = []
    for number in sorted({s.enroll_group for s in course.sections}):
        in_group = [s for s in course.sections if s.enroll_group == number]
        parts = [
            sorted((s for s in in_group if s.component == c), key=lambda s: s.section_id)
            for c in sorted({s.component for s in in_group})
        ]
        for sections in product(*parts):
            clashes = {o.course_id for s in sections for o in others if _clash(s, o)}
            found.append(
                SectionGroup(group=number, sections=list(sections), clashes_with=sorted(clashes))
            )
            if len(found) >= MAX_OPTIONS:
                return found
    return found


def add(
    kept: Schedule, course: Course, chosen_ids: list[str] | None, problem: SolveProblem
) -> ScheduleEdit:
    """BR-31: the first choice that clashes with nothing, or the one asked for; then BR-30."""
    options = groups(course, kept)
    if not options:
        return ScheduleEdit(schedule=kept, refused=f"{course.course_id} has no sections this term.")
    if chosen_ids is not None:
        chosen = next(
            (g for g in options if sorted(s.section_id for s in g.sections) == sorted(chosen_ids)),
            None,
        )
        if chosen is None:
            return ScheduleEdit(schedule=kept, refused="That section choice isn't offered.")
    else:
        chosen = next((g for g in options if not g.clashes_with), options[0])
    sections = [s for s in kept.sections if s.course_id != course.course_id] + chosen.sections
    if course.course_id in kept.course_ids:  # switching sections keeps how it got there
        added = kept.added
    else:
        added = [*kept.added, course.course_id]
    return _checked(kept, sections, added, problem)


def remove(kept: Schedule, course_id: str, problem: SolveProblem) -> ScheduleEdit:
    """BR-33, then BR-30."""
    if course_id not in kept.course_ids:
        return ScheduleEdit(schedule=kept, refused=f"{course_id} isn't in your schedule.")
    if kept.course_ids == [course_id]:
        return ScheduleEdit(schedule=kept, refused=LAST_COURSE)
    sections = [s for s in kept.sections if s.course_id != course_id]
    added = [c for c in kept.added if c != course_id]
    return _checked(kept, sections, added, problem)


def _checked(
    kept: Schedule, sections: list[Section], added: list[str], problem: SolveProblem
) -> ScheduleEdit:
    chosen = list(dict.fromkeys(s.course_id for s in sections))
    credits = sum(problem.courses[c].credits_min for c in chosen if c in problem.courses)
    draft = kept.model_copy(
        update={
            "sections": sections,
            "credits": credits,
            "solver_chosen": [c for c in kept.solver_chosen if c in chosen and c not in added],
        }
    )
    # Courses the student added are pinned in the request (BR-35), but they are not counted as
    # named for the check, so that adding a completed course still warns (SCH-09, G3).
    asked = problem.interpretation
    judged = problem.model_copy(
        update={
            "interpretation": asked.model_copy(
                update={"inclusions": [c for c in asked.inclusions if c not in added]}
            )
        }
    )
    violations = checker.check(draft, judged).violations
    refused = [v for v in violations if v.startswith(REFUSE)]
    if refused:
        return ScheduleEdit(schedule=kept, refused=_refusal(refused, sections))
    return ScheduleEdit(
        schedule=_finish(
            draft.model_copy(
                update={
                    "edited": True,
                    "added": added,
                    "warnings": _plain([v for v in violations if v.startswith(WARN)]),
                    "no_longer_met": _plain([v for v in violations if v.startswith(UNMET)]),
                }
            ),
            problem,
        )
    )


def _refusal(violations: list[str], sections: list[Section]) -> str:
    clashes = [
        f"{a.course_id} and {b.course_id}"
        for a, b in combinations(sections, 2)
        if a.course_id != b.course_id and _clash(a, b)
    ]
    if clashes:
        return f"That would put two classes at the same time: {', '.join(sorted(set(clashes)))}."
    return "That course's sections don't fit together this term, so it can't be added."


def _clash(a: Section, b: Section) -> bool:
    """Whether two sections meet at the same time, as SCH-01 is written in the U2 business rules.
    Used only to choose a group and to explain a refusal: the checker still decides (G2)."""
    if a.start_date and a.end_date and b.start_date and b.end_date:
        if a.end_date < b.start_date or b.end_date < a.start_date:
            return False
    return any(
        set(x.days) & set(y.days) and max(x.start, y.start) < min(x.end, y.end)
        for x in a.meetings
        for y in b.meetings
    )


def _plain(violations: list[str]) -> list[str]:
    """The checker's findings, without the rule code, for the student. No duplicates."""
    sentences = (v.split(": ", 1)[1] for v in violations)
    return list(dict.fromkeys(t[:1].upper() + t[1:] for t in sentences))[:40]


def _finish(schedule: Schedule, problem: SolveProblem) -> Schedule:
    """What the student should know about the edited schedule, by the rules planning uses for a
    solved one (FR-ELG-05): conditions to confirm, enrollment notes and the preferences met."""
    soft = problem.interpretation.soft
    busy = {day for s in schedule.sections for m in s.meetings for day in m.days}
    met = [f"No class on {day}" for day in soft.free_days if day not in busy]
    if schedule.credits == soft.credit_target:
        met.append(f"{schedule.credits:g} credits")
    results = [problem.prereqs[c] for c in schedule.course_ids if c in problem.prereqs]
    return schedule.model_copy(
        update={
            "preferences_met": met,
            "conditions": [
                Condition(
                    course_id=r.course_id,
                    rule_text=r.rule_text[:3000],
                    source_text=r.source_text[:3000],
                    reason=r.reason[:1000],
                )
                for r in results
                if r.status is PrereqStatus.NEEDS_CONFIRMATION
            ],
            "enrollment_notes": [
                EnrollmentNote(course_id=c, text=note[:1000])
                for c in schedule.course_ids
                if c in problem.courses and (note := problem.courses[c].enrollment_note)
            ],
        }
    )
