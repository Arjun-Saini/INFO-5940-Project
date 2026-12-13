"""The schedule solver (SO-1), a CP-SAT model. The only module that imports ortools.

It picks courses, and for each course one enrollment group and one section of every component in
that group. Rule IDs refer to business-rules.md. app.tools.checker tests the results separately.
"""

from __future__ import annotations

import math
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import combinations
from typing import Literal

from ortools.sat.python import cp_model

from app.models.courses import Course, Section
from app.models.planning import (
    HardConstraints,
    PrereqStatus,
    Schedule,
    SolveProblem,
    SolveResult,
    TopicCourse,
)

MAX_SCHEDULES = 3
_LABELS: tuple[Literal["A", "B", "C"], ...] = ("A", "B", "C")
_TIE_BREAK_PART = 40  # choices ranked at once. The weights must fit in 64 bits
_CENTS = 100  # CP-SAT needs whole numbers, so credits are counted in hundredths

# The sections to choose from: enrollment group -> component -> sections.
Options = dict[int, dict[str, list[Section]]]


def _level(course_id: str) -> int:
    return int(course_id.split()[1]) // 1000


def in_fill_pool(course: Course) -> bool:
    """What the solver may add by itself (DEC-27)."""
    return 1 <= _level(course.course_id) <= 4 and any(s.component == "LEC" for s in course.sections)


def exclusive(a: Course, b: Course) -> bool:
    """Cross-listed or forbidden overlaps, whichever of the two says so (SCH-08)."""
    return (
        b.course_id in a.cross_listings + a.forbidden_overlaps
        or a.course_id in b.cross_listings + b.forbidden_overlaps
    )


def clash(a: Section, b: Section) -> bool:
    """SCH-01. An unknown date counts as crossing."""
    dates = (a.start_date, a.end_date, b.start_date, b.end_date)
    if all(dates) and (a.end_date < b.start_date or b.end_date < a.start_date):  # type: ignore[operator]
        return False
    return any(
        x.start < y.end and y.start < x.end and not set(x.days).isdisjoint(y.days)
        for x in a.meetings
        for y in b.meetings
    )


def _within(section: Section, hard: HardConstraints) -> bool:
    return all(
        set(m.days).isdisjoint(hard.no_days)
        and (hard.earliest_start is None or m.start >= hard.earliest_start)
        and (hard.latest_end is None or m.end <= hard.latest_end)
        for m in section.meetings
    )


def options(problem: SolveProblem, course: Course, hard: HardConstraints) -> Options:
    """The sections that fit the limits. A group missing a component is left out."""
    groups: Options = {}
    for section in sorted(course.sections, key=lambda s: s.section_id):
        groups.setdefault(section.enroll_group, {}).setdefault(section.component, [])
    for group, components in groups.items():
        for component in components:
            # Sections at the same time are one choice. A section the student has comes first.
            seen: dict[object, Section] = {}
            for s in sorted(
                course.sections, key=lambda s: (s.section_id not in problem.current, s.section_id)
            ):
                if (s.enroll_group, s.component) != (group, component):
                    continue
                if s.section_id in problem.replace or not _within(s, hard):
                    continue
                times = sorted((sorted(m.days), m.start, m.end) for m in s.meetings)
                seen.setdefault((str(times), s.start_date, s.end_date), s)
            components[component] = list(seen.values())
    return {g: parts for g, parts in groups.items() if all(parts.values())}


def can_take(problem: SolveProblem, course: Course, hard: HardConstraints) -> bool:
    """Whether the course fits the limits by itself, with nothing else in the schedule."""

    def fits(remaining: list[list[Section]], taken: list[Section]) -> bool:
        if not remaining:
            return True
        return any(
            fits(remaining[1:], [*taken, s])
            for s in remaining[0]
            if not any(clash(s, other) for other in taken)
        )

    return any(fits(list(parts.values()), []) for parts in options(problem, course, hard).values())


def swapped_courses(problem: SolveProblem) -> set[str]:
    return {section_id.rpartition("-")[0] for section_id in problem.replace}


def candidates(problem: SolveProblem) -> dict[str, Course]:
    """The courses that could be in a schedule, by course code (SCH-05, 09, 10)."""
    asked = problem.interpretation
    named = set(asked.inclusions)
    selected = {t.course_id for s in asked.topic_sets for t in s.courses if t.selected}
    taken = set(problem.completed)
    taken_courses = [problem.courses[c] for c in taken if c in problem.courses]
    found = {}
    for course_id, course in sorted(problem.courses.items()):
        result = problem.prereqs.get(course_id)
        if result is None or result.status is PrereqStatus.UNMET or course_id in asked.exclusions:
            continue
        if course_id not in named and (
            course_id in taken
            or taken & {*course.cross_listings, *course.forbidden_overlaps}
            or any(exclusive(course, done) for done in taken_courses)
        ):
            continue
        if course_id in named | selected | swapped_courses(problem) or in_fill_pool(course):
            found[course_id] = course
    return found


def credit_goal(problem: SolveProblem) -> float:
    """The target, moved into the credit range if it is outside. Without one, the minimum."""
    limits, target = problem.interpretation.credit_range, problem.interpretation.soft.credit_target
    return limits.min if target is None else min(max(target, limits.min), limits.max)


@dataclass
class _Found:
    cost: int
    courses: list[str]
    sections: list[Section]


@dataclass
class _Model:
    model: cp_model.CpModel
    course: dict[str, cp_model.IntVar]
    section: dict[str, tuple[cp_model.IntVar, Section]]
    cost: cp_model.LinearExpr | int
    kept_cost: cp_model.LinearExpr | int  # how far it is from the current schedule


@dataclass
class _Cuts:
    """What the next schedule must differ from."""

    found: list[_Found] = field(default_factory=list)
    same_courses: bool = False  # only other sections are left to find
    max_kept_cost: int | None = None


def solve(problem: SolveProblem, time_limit_s: float) -> SolveResult:
    """Up to three schedules, best first. The time limit covers all of them together."""
    deadline = time.monotonic() + time_limit_s
    pool = candidates(problem)
    if not {*problem.interpretation.inclusions, *swapped_courses(problem)} <= set(pool):
        return SolveResult(kind="infeasible")

    cuts = _Cuts()
    found = cuts.found
    timed_out = False
    while len(found) < MAX_SCHEDULES:
        built = _build(problem, pool, cuts)
        solver = _solver(deadline)
        status = solver.solve(built.model)
        if status == cp_model.MODEL_INVALID:
            raise RuntimeError("The solver refused the model.")
        if status == cp_model.UNKNOWN:
            timed_out = True
            break
        if status == cp_model.INFEASIBLE:
            if not found or cuts.same_courses:
                break
            # There are no more sets of courses, so look for other sections of these (DEC-08).
            cuts.same_courses = True
            continue
        if status == cp_model.OPTIMAL:
            solver = _first_by_code(built, solver, deadline)
        courses = [c for c, chosen in built.course.items() if solver.value(chosen)]
        sections = [s for chosen, s in built.section.values() if solver.value(chosen)]
        if cuts.max_kept_cost is None:
            cuts.max_kept_cost = solver.value(built.kept_cost)
        found.append(_Found(solver.value(built.cost), courses, sections))

    if not found:
        return SolveResult(kind="timeout" if timed_out else "infeasible")
    found.sort(key=lambda f: (f.cost, f.courses, [s.section_id for s in f.sections]))
    return SolveResult(
        kind="schedules",
        schedules=[
            _schedule(problem, label, f) for label, f in zip(_LABELS, found, strict=False)
        ],
    )  # fmt: skip


def _solver(deadline: float) -> cp_model.CpSolver:
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1
    solver.parameters.random_seed = 0
    solver.parameters.max_time_in_seconds = max(deadline - time.monotonic(), 0)
    return solver


def _first_by_code(built: _Model, best: cp_model.CpSolver, deadline: float) -> cp_model.CpSolver:
    """Of the schedules that are equally good, the first by course code and then by section.

    Which of them the solver finds by itself depends on the machine, so without this the same
    request could give different schedules on different laptops.
    """
    model = built.model
    model.add(built.cost == round(best.objective_value))
    for choices in (
        [chosen for _, chosen in sorted(built.course.items())],
        [built.section[s][0] for s in sorted(built.section)],
    ):
        # Earlier ones outweigh all later ones. In parts, because the weights double each time.
        for start in range(0, len(choices), _TIE_BREAK_PART):
            part = choices[start : start + _TIE_BREAK_PART]
            model.maximize(sum(2**i * chosen for i, chosen in enumerate(reversed(part))))
            solver = _solver(deadline)
            if solver.solve(model) != cp_model.OPTIMAL:
                return best  # out of time: what was found is still one of the best
            best = solver
            for chosen in part:
                model.add(chosen == best.value(chosen))
    return best


def _schedule(problem: SolveProblem, label: Literal["A", "B", "C"], found: _Found) -> Schedule:
    asked = problem.interpretation
    selected = {t.course_id for s in asked.topic_sets for t in s.courses if t.selected}
    return Schedule(
        label=label,
        sections=sorted(found.sections, key=lambda s: s.section_id),
        credits=sum(problem.courses[c].credits_min for c in found.courses),
        solver_chosen=[c for c in found.courses if c not in selected.union(asked.inclusions)],
    )


def _build(problem: SolveProblem, pool: dict[str, Course], cuts: _Cuts) -> _Model:
    asked = problem.interpretation
    model = cp_model.CpModel()
    course = {c: model.new_bool_var(c) for c in pool}
    section: dict[str, tuple[cp_model.IntVar, Section]] = {}

    for course_id, entry in pool.items():  # SCH-02, SCH-04
        groups = []
        for group, components in options(problem, entry, asked.hard).items():
            taken = model.new_bool_var(f"{course_id} group {group}")
            groups.append(taken)
            for sections in components.values():
                picks = [model.new_bool_var(s.section_id) for s in sections]
                section |= {s.section_id: (p, s) for s, p in zip(sections, picks, strict=True)}
                model.add(sum(picks) == taken)
        model.add(sum(groups) == course[course_id])

    for (a, first), (b, second) in combinations(section.values(), 2):  # SCH-01
        if clash(first, second):
            model.add_at_most_one(a, b)
    for x, y in combinations(pool.values(), 2):  # SCH-08
        if exclusive(x, y):
            model.add_at_most_one(course[x.course_id], course[y.course_id])
    for course_id in {*asked.inclusions, *swapped_courses(problem)}:  # SCH-06, SCH-12
        model.add(course[course_id] == 1)

    credits = {c: round(entry.credits_min * _CENTS) for c, entry in pool.items()}
    total = sum(credits[c] * chosen for c, chosen in course.items())
    low = math.ceil(asked.credit_range.min * _CENTS - 1e-6)  # SCH-03
    high = math.floor(asked.credit_range.max * _CENTS + 1e-6)
    model.add(total >= low)
    model.add(total <= high)

    selected = _topic_sets(model, problem, course)  # SCH-07

    goal = math.ceil(credit_goal(problem) * _CENTS - 1e-6)
    added = [c for c in pool if c not in selected.union(asked.inclusions)]
    for course_id in added:  # SCH-10
        if course_id not in swapped_courses(problem):
            model.add(total - credits[course_id] < goal).only_enforce_if(course[course_id])

    for old in cuts.found:
        # Differ in a course. Once no other courses are left, differing in a section is enough.
        different = [v.negated() if c in old.courses else v for c, v in course.items()]
        if cuts.same_courses:
            different += [section[s.section_id][0].negated() for s in old.sections]
        model.add_bool_or(different)

    # --- Cost, from least to most important. Each step outweighs everything before it.
    cost: cp_model.LinearExpr | int = 0
    weight = 1

    def then(term: cp_model.LinearExpr | int, most: int) -> None:
        nonlocal cost, weight
        cost = cost + weight * term
        weight *= most + 1

    then(sum(max(4 - _level(c), 0) * course[c] for c in added), 3 * len(added))
    then(sum(course[c] for c in added), len(added))

    misses = []
    for day in asked.soft.free_days:
        busy = model.new_bool_var(f"class on {day}")
        misses.append(busy)
        for chosen, s in section.values():
            if any(day in m.days for m in s.meetings):
                model.add_implication(chosen, busy)
    distance = model.new_int_var(0, high, "distance from the credit target")
    if asked.soft.credit_target is not None:
        model.add_abs_equality(distance, total - goal)
    else:
        model.add(distance == 0)
    then(_CENTS * sum(misses) + distance, _CENTS * len(misses) + high)

    unsure = [c for c in pool if problem.prereqs[c].status is PrereqStatus.NEEDS_CONFIRMATION]
    then(sum(course[c] for c in unsure), len(unsure))

    had = [c for c in course if c in {s.rpartition("-")[0] for s in problem.current}]
    had_sections = [s for s in problem.current if s in section]
    changed = sum(section[s][0].negated() for s in had_sections)
    dropped = sum(course[c].negated() for c in had)
    kept_cost = dropped * (len(had_sections) + 1) + changed
    then(kept_cost, (len(had) + 1) * (len(had_sections) + 1))
    if cuts.max_kept_cost is not None:
        model.add(kept_cost <= cuts.max_kept_cost)

    model.minimize(cost)
    return _Model(model, course, section, cost, kept_cost)


def _topic_sets(
    model: cp_model.CpModel, problem: SolveProblem, course: dict[str, cp_model.IntVar]
) -> set[str]:
    """Give each selected course to one set. One the student named may also be extra."""
    asked = problem.interpretation
    places: dict[str, list[cp_model.IntVar]] = {}
    for topic_set in asked.topic_sets:
        counted = []
        for course_id in _selected(topic_set.courses):
            if course_id in course:
                place = model.new_bool_var(f"{course_id} counts as {topic_set.tag}")
                counted.append(place)
                places.setdefault(course_id, []).append(place)
        model.add(sum(counted) == topic_set.count)
    for course_id, options_ in places.items():
        if course_id in asked.inclusions:
            model.add(sum(options_) <= course[course_id])
        else:
            model.add(sum(options_) == course[course_id])
    return {c for s in asked.topic_sets for c in _selected(s.courses)}


def _selected(courses: list[TopicCourse]) -> Iterator[str]:
    yield from dict.fromkeys(t.course_id for t in courses if t.selected)
