"""A second, deliberately simple version of the scheduling rules, for the property tests.

It tries every combination, so it only works on small terms. It imports no app code except the
models, because agreeing with the solver and the checker means little if they share code.
"""

from __future__ import annotations

from datetime import date
from itertools import combinations, permutations, product

from app.models.courses import Course, Section
from app.models.planning import SolveProblem

Picked = dict[str, tuple[Section, ...]]


def _minutes(t) -> int:
    return t.hour * 60 + t.minute


def _busy(section: Section) -> set[tuple[str, int]]:
    return {
        (day, minute)
        for m in section.meetings
        for day in m.days
        for minute in range(_minutes(m.start), _minutes(m.end))
    }


def _same_weeks(a: Section, b: Section) -> bool:
    if None in (a.start_date, a.end_date, b.start_date, b.end_date):
        return True
    return max(a.start_date, b.start_date) <= min(a.end_date, b.end_date)


def related(a: Course, b: Course) -> bool:
    return (
        b.course_id in a.cross_listings
        or b.course_id in a.forbidden_overlaps
        or a.course_id in b.cross_listings
        or a.course_id in b.forbidden_overlaps
    )


def _selected(problem: SolveProblem) -> list[set[str]]:
    return [
        {t.course_id for t in s.courses if t.selected} for s in problem.interpretation.topic_sets
    ]


def added(problem: SolveProblem, courses) -> list[str]:
    asked = set(problem.interpretation.inclusions).union(*_selected(problem))
    return [c for c in courses if c not in asked]


def goal(problem: SolveProblem) -> float:
    asked = problem.interpretation
    low, high, target = asked.credit_range.min, asked.credit_range.max, asked.soft.credit_target
    return low if target is None or target < low else high if target > high else target


def _topics_work(problem: SolveProblem, courses: list[str]) -> bool:
    """Try handing the places in every set to every ordering of the courses."""
    sets = _selected(problem)
    places = [i for i, s in enumerate(problem.interpretation.topic_sets) for _ in range(s.count)]
    useful = [c for c in courses if any(c in s for s in sets)]
    must = set(useful) - set(problem.interpretation.inclusions)
    return any(
        must <= set(order) and all(c in sets[i] for c, i in zip(order, places, strict=True))
        for order in permutations(useful, len(places))
    )


def valid(problem: SolveProblem, picked: Picked) -> bool:
    asked, courses = problem.interpretation, [problem.courses[c] for c in picked]
    sections = [s for group in picked.values() for s in group]
    if not set(asked.inclusions) <= set(picked):
        return False
    if any(
        c in asked.exclusions or problem.prereqs[c].status.value == "unmet" for c in picked
    ) or any(related(a, b) for a, b in combinations(courses, 2)):
        return False
    for course in courses:
        if course.course_id in asked.inclusions:
            continue
        for done in problem.completed:
            stand_in = Course(course_id=done, title="", credits_min=0, credits_max=0)
            if done == course.course_id or related(course, problem.courses.get(done, stand_in)):
                return False
    for s in sections:
        for m in s.meetings:
            if set(m.days) & set(asked.hard.no_days):
                return False
            if asked.hard.earliest_start and m.start < asked.hard.earliest_start:
                return False
            if asked.hard.latest_end and m.end > asked.hard.latest_end:
                return False
    if any(_same_weeks(a, b) and _busy(a) & _busy(b) for a, b in combinations(sections, 2)):
        return False

    total = sum(c.credits_min for c in courses)
    if not asked.credit_range.min <= total <= asked.credit_range.max:
        return False
    swapped = {s.split("-")[0] for s in problem.replace}
    if not swapped <= set(picked) or {s.section_id for s in sections} & set(problem.replace):
        return False
    for c in set(added(problem, picked)) - swapped:
        course = problem.courses[c]
        if c.split()[1][0] not in "1234" or not any(s.component == "LEC" for s in course.sections):
            return False
        if total - course.credits_min >= goal(problem):
            return False
    return _topics_work(problem, list(picked))


def kept_cost(problem: SolveProblem, picked: Picked) -> tuple[int, int]:
    had = {s.split("-")[0] for s in problem.current}
    ids = {s.section_id for group in picked.values() for s in group}
    return len(had - set(picked)), len(set(problem.current) - ids)


def cost(problem: SolveProblem, picked: Picked) -> tuple:
    """Lower is better, most important first (business-logic-model.md section 3)."""
    soft = problem.interpretation.soft
    days = {d for group in picked.values() for s in group for m in s.meetings for d in m.days}
    total = sum(problem.courses[c].credits_min for c in picked)
    extra = added(problem, picked)
    return (
        *kept_cost(problem, picked),
        sum(problem.prereqs[c].status.value == "needs_confirmation" for c in picked),
        len(days & set(soft.free_days))
        + (abs(total - goal(problem)) if soft.credit_target is not None else 0),
        len(extra),
        sum(max(0, 4 - int(c.split()[1][0])) for c in extra),
    )


def look(picked: Picked) -> tuple:
    """What the student sees: two section choices at the same times look the same."""
    return tuple(
        (c, tuple(sorted((s.component, s.enroll_group, str(s.meetings), s.start_date or date.min,
                          s.end_date or date.min) for s in group)))
        for c, group in sorted(picked.items())
    )  # fmt: skip


def every_schedule(problem: SolveProblem) -> list[Picked]:
    ways = {}
    for course_id, course in problem.courses.items():
        ways[course_id] = []
        for group in {s.enroll_group for s in course.sections}:
            mine = [s for s in course.sections if s.enroll_group == group]
            kinds = [[s for s in mine if s.component == k] for k in {s.component for s in mine}]
            ways[course_id] += product(*kinds)
    return [
        picked
        for size in range(1, len(ways) + 1)
        for chosen in combinations(sorted(ways), size)
        for sections in product(*(ways[c] for c in chosen))
        if valid(problem, picked := dict(zip(chosen, sections, strict=True)))
    ]


def picked_in(schedule) -> Picked:
    return {c: tuple(s for s in schedule.sections if s.course_id == c) for c in schedule.course_ids}
