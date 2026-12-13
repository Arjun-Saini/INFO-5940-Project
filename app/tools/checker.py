"""The separate schedule check (CK-1, FR-ELG-08).

Written from the rules in business-rules.md, not from the solver. It shares no code with the solver
(rule R4), so a mistake there does not pass unnoticed here. It judges what a schedule contains, not
how it was found.
"""

from __future__ import annotations

from itertools import combinations

from app.models.courses import Course, Section
from app.models.planning import (
    CheckReport,
    PrereqStatus,
    Schedule,
    SolveProblem,
    TopicSet,
)

_TOLERANCE = 1e-6  # credits are decimals


def check(schedule: Schedule, problem: SolveProblem) -> CheckReport:
    """Every rule this schedule breaks."""
    asked = problem.interpretation
    chosen = schedule.course_ids
    unknown = [c for c in chosen if c not in problem.courses]
    if unknown:
        return CheckReport(violations=[f"SCH-02: {c} is not in the catalog" for c in unknown])

    courses = [problem.courses[c] for c in chosen]
    named = set(asked.inclusions)
    selected = {t.course_id for s in asked.topic_sets for t in s.courses if t.selected}
    extra = [c for c in courses if c.course_id not in named | selected]
    return CheckReport(
        violations=[
            *_overlaps(schedule.sections),
            *_components(schedule.sections, courses),
            *_credits(schedule, courses, problem),
            *_limits(schedule.sections, problem),
            *_eligibility(chosen, problem),
            *(f"SCH-06: {c} was asked for but is missing" for c in asked.inclusions
              if c not in chosen),
            *_topics(chosen, named, asked.topic_sets),
            *(f"SCH-08: {a.course_id} and {b.course_id} can't be taken together"
              for a, b in combinations(courses, 2) if _exclusive(a, b)),
            *_already_taken([c for c in courses if c.course_id not in named], problem),
            *_extras(extra, courses, problem),
            *_labels(schedule, extra),
            *_swaps(schedule, problem),
        ]
    )  # fmt: skip


def _overlaps(sections: list[Section]) -> list[str]:
    return [
        f"SCH-01: {a.section_id} and {b.section_id} overlap"
        for a, b in combinations(sections, 2)
        if _clash(a, b)
    ]


def _clash(a: Section, b: Section) -> bool:
    if a.start_date and a.end_date and b.start_date and b.end_date:
        if a.end_date < b.start_date or b.end_date < a.start_date:
            return False
    for x in a.meetings:
        for y in b.meetings:
            if set(x.days) & set(y.days) and max(x.start, y.start) < min(x.end, y.end):
                return True
    return False


def _components(sections: list[Section], courses: list[Course]) -> list[str]:
    found = []
    for course in courses:
        mine = [s for s in sections if s.course_id == course.course_id]
        if any(s not in course.sections for s in mine):
            found.append(f"SCH-02: {course.course_id} has a section that is not in the catalog")
        if len({s.enroll_group for s in mine}) != 1:
            found.append(f"SCH-02: {course.course_id} mixes enrollment groups")
            continue
        needed = {
            s.component for s in course.sections if s.enroll_group == mine[0].enroll_group
        }  # fmt: skip
        if sorted(s.component for s in mine) != sorted(needed):
            found.append(f"SCH-02: {course.course_id} needs one each of {sorted(needed)}")
    return found


def _credits(schedule: Schedule, courses: list[Course], problem: SolveProblem) -> list[str]:
    limits = problem.interpretation.credit_range
    total = sum(c.credits_min for c in courses)
    found = []
    if abs(total - schedule.credits) > _TOLERANCE:
        found.append(f"SCH-03: the credits add up to {total:g}, not {schedule.credits:g}")
    if not limits.min - _TOLERANCE <= total <= limits.max + _TOLERANCE:
        found.append(f"SCH-03: {total:g} credits is outside {limits.min:g} to {limits.max:g}")
    return found


def _limits(sections: list[Section], problem: SolveProblem) -> list[str]:
    hard = problem.interpretation.hard
    found = []
    for section in sections:
        for meeting in section.meetings:
            if set(meeting.days) & set(hard.no_days):
                found.append(f"SCH-04: {section.section_id} meets on a day with no class")
            if hard.earliest_start and meeting.start < hard.earliest_start:
                found.append(f"SCH-04: {section.section_id} starts too early")
            if hard.latest_end and meeting.end > hard.latest_end:
                found.append(f"SCH-04: {section.section_id} ends too late")
    return found


def _eligibility(chosen: list[str], problem: SolveProblem) -> list[str]:
    found = []
    for course_id in chosen:
        result = problem.prereqs.get(course_id)
        if result is None or result.status is PrereqStatus.UNMET:
            found.append(f"SCH-05: the prerequisites of {course_id} are not met")
        if course_id in problem.interpretation.exclusions:
            found.append(f"SCH-05: {course_id} is excluded")
    return found


def _topics(chosen: list[str], named: set[str], topic_sets: list[TopicSet]) -> list[str]:
    """Whether each course can be given to one set so that every set has exactly its number."""
    members = [{t.course_id for t in s.courses if t.selected} for s in topic_sets]
    # The places left in each set, for every way of placing the courses so far.
    ways = {tuple(s.count for s in topic_sets)}
    for course_id in chosen:
        homes = [i for i, ids in enumerate(members) if course_id in ids]
        if not homes:
            continue
        placed = {
            (*left[:i], left[i] - 1, *left[i + 1 :]) for left in ways for i in homes if left[i]
        }
        ways = placed | ways if course_id in named else placed
    if any(not any(left) for left in ways):
        return []
    wanted = ", ".join(f"{s.count} {s.tag}" for s in topic_sets)
    return [f"SCH-07: the topic courses are not exactly {wanted}"]


def _exclusive(a: Course, b: Course) -> bool:
    return (
        b.course_id in (*a.cross_listings, *a.forbidden_overlaps)
        or a.course_id in (*b.cross_listings, *b.forbidden_overlaps)
    )  # fmt: skip


def _already_taken(courses: list[Course], problem: SolveProblem) -> list[str]:
    found = []
    for course in courses:
        for done in problem.completed:
            taken = problem.courses.get(done)
            if course.course_id == done:
                found.append(f"SCH-09: {done} is already completed")
            elif done in (*course.cross_listings, *course.forbidden_overlaps) or (
                taken and _exclusive(course, taken)
            ):
                found.append(f"SCH-09: {course.course_id} repeats {done}, already completed")
    return found


def _extras(extra: list[Course], courses: list[Course], problem: SolveProblem) -> list[str]:
    """Courses the student did not ask for: from the fill pool, and no more than needed."""
    asked = problem.interpretation
    kept = {section_id.rpartition("-")[0] for section_id in problem.replace}
    goal = asked.credit_range.min
    if asked.soft.credit_target is not None:
        goal = max(goal, min(asked.soft.credit_target, asked.credit_range.max))
    total = sum(c.credits_min for c in courses)

    found = []
    for course in extra:
        if course.course_id in kept:
            continue
        level = int(course.course_id.split()[1]) // 1000
        if level not in (1, 2, 3, 4) or all(s.component != "LEC" for s in course.sections):
            found.append(f"SCH-10: {course.course_id} is not in the fill pool")
        if total - course.credits_min >= goal - _TOLERANCE:
            found.append(f"SCH-10: {course.course_id} is not needed")
    return found


def _labels(schedule: Schedule, extra: list[Course]) -> list[str]:
    if sorted(schedule.solver_chosen) == sorted(c.course_id for c in extra):
        return []
    return ["SCH-11: the solver-chosen labels are wrong"]


def _swaps(schedule: Schedule, problem: SolveProblem) -> list[str]:
    present = {s.section_id for s in schedule.sections}
    found = []
    for section_id in problem.replace:
        course_id = section_id.rpartition("-")[0]
        if section_id in present:
            found.append(f"SCH-12: {section_id} was not swapped")
        if course_id not in schedule.course_ids:
            found.append(f"SCH-12: {course_id} was dropped instead of swapped")
    return found
