"""The planning service (SV-2): the single solving path for the buttons and the chat tool."""

from __future__ import annotations

from itertools import combinations

from app.config import get_settings
from app.db import courses_repo
from app.models.agent import AgentContext, ToolFailure
from app.models.planning import (
    Condition,
    ConstraintChanges,
    EnrollmentNote,
    HardConstraints,
    Interpretation,
    PrereqStatus,
    Schedule,
    SoftPreferences,
    SolveProblem,
    SolveResult,
)
from app.tools import checker, prereqs, solver
from app.tracing import get_logger

MAX_CONFLICTS = 20


def _union[T](first: list[T], second: list[T]) -> list[T]:
    return list(dict.fromkeys([*first, *second]))


def apply_changes(interpretation: Interpretation, changes: ConstraintChanges) -> Interpretation:
    """Apply a refinement, keeping every constraint it does not mention (FR-REF-01, 02).

    Removals come first, so one change can drop "nothing before 10" and add "nothing before 9".
    Otherwise two limits on the same thing combine to the stricter one. Applying the same change
    twice gives the same result as once.
    """
    hard, soft = interpretation.hard.model_copy(), interpretation.soft.model_copy()
    for name in changes.remove:
        target, blank = (
            (hard, HardConstraints()) if name in HardConstraints.model_fields
            else (soft, SoftPreferences())
        )  # fmt: skip
        setattr(target, name, getattr(blank, name))

    if add := changes.add_hard:
        hard.no_days = _union(hard.no_days, add.no_days)
        hard.required_categories = _union(hard.required_categories, add.required_categories)
        if add.earliest_start:
            hard.earliest_start = max(hard.earliest_start or add.earliest_start, add.earliest_start)
        if add.latest_end:
            hard.latest_end = min(hard.latest_end or add.latest_end, add.latest_end)
    if wish := changes.add_soft:
        soft.free_days = _union(soft.free_days, wish.free_days)
        soft.credit_target = wish.credit_target or soft.credit_target
        soft.low_workload = soft.low_workload or wish.low_workload

    pinned, excluded = set(changes.pin), set(changes.exclude)
    return interpretation.model_copy(
        update={
            "hard": hard,
            "soft": soft,
            "credit_range": changes.set_credit_range or interpretation.credit_range,
            "inclusions": [
                c for c in _union(interpretation.inclusions, changes.pin) if c not in excluded
            ],
            "exclusions": [
                c for c in _union(interpretation.exclusions, changes.exclude) if c not in pinned
            ],
        }
    )


def solve_with_checks(
    interpretation: Interpretation, changes: ConstraintChanges, ctx: AgentContext
) -> SolveResult:
    """Up to three schedules that pass the solver and the separate checker.

    `interpretation` already includes `changes`. If there are changes, `ctx.working_schedule` is
    kept as it is where possible, except for `changes.replace_sections`.
    """
    if interpretation.hard.required_categories:  # DEC-28
        raise ToolFailure("unavailable", "Requirement categories aren't supported yet.")
    problem = _problem(interpretation, changes, ctx)
    if conflicts := _conflicts(problem):
        return SolveResult(kind="infeasible", conflicts=conflicts[:MAX_CONFLICTS])

    solved = solver.solve(problem, get_settings().solver_time_limit_s)
    passed, rejected = [], []
    for schedule in solved.schedules:
        violations = checker.check(schedule, problem).violations
        rejected += [f"{schedule.label}: {violation}" for violation in violations]
        if not violations:
            passed.append(schedule)
    if rejected:
        # The rules only. What was wrong goes to the trace, with the student's other data.
        rules = sorted({entry.split(": ")[1] for entry in rejected})
        get_logger("planning").error("the checker rejected a schedule: %s", ", ".join(rules))
        if not passed:  # a bug in the solver or the checker, so never "no schedule exists"
            raise ToolFailure(
                "failed", "Every schedule failed the separate check.", rejected=rejected
            )
    return solved.model_copy(
        update={
            "schedules": [
                _finish(schedule.model_copy(update={"label": label}), problem)
                for label, schedule in zip("ABC", passed, strict=False)
            ],
            "rejected": rejected,
        }
    )


def _problem(
    interpretation: Interpretation, changes: ConstraintChanges, ctx: AgentContext
) -> SolveProblem:
    current: list[str] = []
    if ctx.working_schedule and changes != ConstraintChanges():
        current = [s.section_id for s in ctx.working_schedule.sections]
    for section_id in changes.replace_sections:
        if section_id not in current:
            raise ToolFailure("missing_info", f"{section_id} isn't in the current schedule.")
    courses = courses_repo.all_courses()
    return SolveProblem(
        interpretation=interpretation,
        courses={c.course_id: c for c in courses},
        prereqs=prereqs.evaluate_all(courses, ctx.completed_courses, ctx.reported_equivalents),
        completed=ctx.completed_courses,
        current=current,
        replace=changes.replace_sections,
    )


def _conflicts(problem: SolveProblem) -> list[str]:
    """Reasons there can be no schedule, each proved by one fact. Nothing is guessed."""
    asked, hard = problem.interpretation, problem.interpretation.hard
    found = []
    named = [problem.courses[c] for c in asked.inclusions if c in problem.courses]
    found += [f"{c} isn't in this term's catalog." for c in asked.inclusions if c not in
              problem.courses]  # fmt: skip

    swapped = solver.swapped_courses(problem)
    for course_id in dict.fromkeys([*asked.inclusions, *sorted(swapped)]):
        result = problem.prereqs.get(course_id)
        if result and result.status is PrereqStatus.UNMET:
            found.append(f"You haven't met the prerequisites for {course_id}.")
    for course in named:
        course_id = course.course_id
        if course_id in swapped or solver.can_take(problem, course, hard):
            continue
        if solver.can_take(problem, course, HardConstraints()):
            found.append(f"Every way to take {course_id} breaks a limit on days or times.")
        else:
            found.append(f"The catalog has no workable set of sections for {course_id}.")
    for course_id in sorted(swapped):
        swap = problem.courses.get(course_id)
        if swap is None or not solver.can_take(problem, swap, hard):
            found.append(f"{course_id} has no other section that fits.")

    for a, b in combinations(named, 2):
        if solver.exclusive(a, b):
            found.append(f"{a.course_id} and {b.course_id} can't be taken together.")

    possible = {
        course_id
        for course_id, course in solver.candidates(problem).items()
        if solver.can_take(problem, course, hard)
    }
    for topic_set in asked.topic_sets:
        ready = {t.course_id for t in topic_set.courses if t.selected} & possible
        if len(ready) < topic_set.count:
            amount = f"Only {len(ready)}" if ready else "None"
            verb = "is" if len(ready) < 2 else "are"
            found.append(
                f"{amount} of the selected {topic_set.tag} courses {verb} possible, "
                f"and you asked for {topic_set.count}."
            )

    credits = sum(c.credits_min for c in named)
    if credits > asked.credit_range.max:
        found.append(
            f"The courses you named add up to {credits:g} credits, over your maximum of "
            f"{asked.credit_range.max:g}."
        )
    return found


def _finish(schedule: Schedule, problem: SolveProblem) -> Schedule:
    """Add what the student should know about a schedule that passed (FR-ELG-05, FR-PLN-06)."""
    soft = problem.interpretation.soft
    busy = {day for s in schedule.sections for m in s.meetings for day in m.days}
    met = [f"No class on {day}" for day in soft.free_days if day not in busy]
    if schedule.credits == soft.credit_target:
        met.append(f"{schedule.credits:g} credits")
    results = [problem.prereqs[c] for c in schedule.course_ids]
    return schedule.model_copy(
        update={
            "preferences_met": met,
            "conditions": [
                Condition(
                    course_id=r.course_id,
                    rule_text=_clip(r.rule_text, 3000),
                    source_text=r.source_text,
                    reason=_clip(r.reason, 1000),
                )
                for r in results
                if r.status is PrereqStatus.NEEDS_CONFIRMATION
            ],
            "enrollment_notes": [
                EnrollmentNote(course_id=c, text=note)
                for c in schedule.course_ids
                if (note := problem.courses[c].enrollment_note)
            ],
        }
    )


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"
