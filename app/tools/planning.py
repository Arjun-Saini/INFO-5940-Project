"""The planning service (SV-2): the single solving path for the buttons and the chat tool."""

from __future__ import annotations

from app.models.agent import AgentContext, ToolFailure
from app.models.planning import (
    ConstraintChanges,
    HardConstraints,
    Interpretation,
    SoftPreferences,
    SolveResult,
)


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
    """CONTRACT (U2): up to three schedules that pass the solver and the separate checker.

    `interpretation` already includes `changes`. `changes` is passed for `replace_sections`, which
    refers to `ctx.working_schedule`: swap those sections and keep the rest where feasible.
    """
    raise ToolFailure("unavailable", "Building schedules isn't available yet.")
