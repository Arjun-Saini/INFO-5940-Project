"""solve_schedule (T-4): lets the planner agent re-solve with a change."""

from __future__ import annotations

from datetime import time
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.models.agent import AgentContext, ToolFailure, ToolInput
from app.models.courses import CourseId, Day, SectionId
from app.models.planning import (
    ConstraintChanges,
    CreditRange,
    HardConstraints,
    Interpretation,
    SoftPreferences,
    SolveResult,
)
from app.tools import grounding, ownership, planning


class SolveScheduleInput(ToolInput):
    """ConstraintChanges, flattened for small models."""

    replace_sections: list[SectionId] = Field(
        default_factory=list, max_length=10, description="Section IDs to swap out."
    )
    no_class_days: list[Day] = Field(
        default_factory=list, max_length=7, description="Days that must have no class."
    )
    no_class_before: time | None = Field(None, description="Earliest start, as HH:MM (24-hour).")
    no_class_after: time | None = Field(None, description="Latest end, as HH:MM (24-hour).")
    prefer_free_days: list[Day] = Field(
        default_factory=list, max_length=7, description="Days the student would like free."
    )
    lighter_workload: bool = Field(False, description="True if the student wants a lighter load.")
    add_courses: list[CourseId] = Field(
        default_factory=list, max_length=10, description="Courses that must be in the schedule."
    )
    drop_courses: list[CourseId] = Field(
        default_factory=list, max_length=10, description="Courses that must not be in it."
    )
    credit_min: float | None = Field(
        None, ge=1, le=30, description="Only if the student gives a credit limit."
    )
    credit_max: float | None = Field(
        None, ge=1, le=30, description="Only if the student gives a credit limit."
    )
    remove_constraints: list[
        Literal[
            "no_days", "earliest_start", "latest_end", "free_days", "credit_target", "low_workload"
        ]
    ] = Field(
        default_factory=list, max_length=6, description="Earlier limits the student is dropping."
    )


class SolveScheduleOutput(BaseModel):
    result: SolveResult
    interpretation: Interpretation  # with the change applied
    ignored: list[str] = []  # arguments the student did not ask for, for the trace


def _grounded(args: SolveScheduleInput, request: str) -> tuple[SolveScheduleInput, list[str]]:
    """Keep only the limits the student's request supports, and name the arguments that changed."""
    credit = grounding.stated_credits(request)
    kept = args.model_copy(
        update={
            "no_class_days": grounding.stated_days(args.no_class_days, request),
            "prefer_free_days": grounding.stated_days(args.prefer_free_days, request),
            "no_class_before": grounding.stated_time(args.no_class_before, request),
            "no_class_after": grounding.stated_time(args.no_class_after, request),
            "lighter_workload": args.lighter_workload and grounding.mentions_workload(request),
            "credit_min": args.credit_min if args.credit_min in credit else None,
            "credit_max": args.credit_max if args.credit_max in credit else None,
            "remove_constraints": [
                name for name in args.remove_constraints if grounding.mentions(name, request)
            ],
        }
    )
    before, after = args.model_dump(), kept.model_dump()
    return kept, [name for name in before if before[name] != after[name]]


def _to_changes(args: SolveScheduleInput, current: Interpretation) -> ConstraintChanges:
    credit_range = None
    if args.credit_min is not None or args.credit_max is not None:
        low = args.credit_min if args.credit_min is not None else current.credit_range.min
        high = args.credit_max if args.credit_max is not None else current.credit_range.max
        # "Keep it under 10" also lowers a minimum of 12 that the student never asked for.
        if args.credit_min is None:
            low = min(low, high)
        if args.credit_max is None:
            high = max(low, high)
        credit_range = CreditRange(min=low, max=high)
    return ConstraintChanges(
        replace_sections=args.replace_sections,
        add_hard=HardConstraints(
            no_days=args.no_class_days,
            earliest_start=args.no_class_before,
            latest_end=args.no_class_after,
        ),
        add_soft=SoftPreferences(
            free_days=args.prefer_free_days, low_workload=args.lighter_workload
        ),
        remove=args.remove_constraints,
        pin=args.add_courses,
        exclude=args.drop_courses,
        set_credit_range=credit_range,
    )


def solve_schedule(args: SolveScheduleInput, ctx: AgentContext) -> SolveScheduleOutput:
    args, ignored = _grounded(args, ctx.request)
    if not any(args.model_dump().values()):
        raise ToolFailure("missing_info", "Say what to change about the schedule.")
    if ctx.interpretation is None:
        raise ToolFailure("missing_info", "Describe the schedule you want first.")

    current = ctx.working_schedule.sections if ctx.working_schedule else []
    in_schedule = {section.section_id for section in current}
    for section_id in args.replace_sections:
        ownership.require_catalog_section(section_id)
        if section_id not in in_schedule:
            raise ToolFailure("missing_info", f"{section_id} isn't in the current schedule.")
    for course_id in [*args.add_courses, *args.drop_courses]:
        ownership.require_catalog_course(course_id)

    try:
        changes = _to_changes(args, ctx.interpretation)
    except ValidationError as exc:
        raise ToolFailure("invalid_args", exc.errors()[0]["msg"]) from exc
    updated = planning.apply_changes(ctx.interpretation, changes)
    return SolveScheduleOutput(
        result=planning.solve_with_checks(updated, changes, ctx),
        interpretation=updated,
        ignored=ignored,
    )
